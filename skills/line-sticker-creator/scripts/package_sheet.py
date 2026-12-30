"""Split an approved transparent sheet and validate a LINE-format ZIP.
Requires Pillow. No image generation or automatic background guessing.
"""
from __future__ import annotations
import argparse, hashlib, io, json, zipfile
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

def png_bytes(im, budget):
    im = im.convert("RGBA")
    def encode(pic):
        stream = io.BytesIO()
        pic.save(stream, format="PNG", optimize=True, compress_level=9, dpi=(72,72))
        return stream.getvalue()
    blob = encode(im)
    if len(blob) <= budget:
        return blob, "RGBA lossless"
    for colors in (256,192,128,96,64):
        q = im.quantize(colors=colors, method=Image.Quantize.FASTOCTREE,
                        dither=Image.Dither.NONE)
        blob = encode(q)
        if len(blob) <= budget:
            return blob, f"indexed {colors}"
    raise ValueError("Cannot meet byte budget without further quality review")

def fit(pic, size, margin):
    pic = pic.convert("RGBA")
    bounds = pic.getchannel("A").getbbox()
    if not bounds:
        raise ValueError("Empty image")
    pic = pic.crop(bounds)
    scale=min((size[0]-2*margin)/pic.width,(size[1]-2*margin)/pic.height)
    pic=pic.resize((max(1,round(pic.width*scale)),max(1,round(pic.height*scale))),Image.Resampling.LANCZOS)
    canvas = Image.new("RGBA",size)
    canvas.alpha_composite(pic,((size[0]-pic.width)//2,(size[1]-pic.height)//2))
    return canvas

def font(size):
    for filename in ("C:/Windows/Fonts/msjh.ttc","C:/Windows/Fonts/arial.ttf"):
        if Path(filename).exists():
            return ImageFont.truetype(filename,size)
    return ImageFont.load_default()

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("sheet",type=Path)
    p.add_argument("--manifest",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--columns",type=int,default=4)
    p.add_argument("--rows",type=int,default=6)
    p.add_argument("--budget",type=int,default=200000)
    p.add_argument("--segment-components",action="store_true",help="Group connected artwork by grid slot; requires numpy and OpenCV")
    p.add_argument("--split-y",type=int,nargs=2,action="append",default=[],metavar=("LABEL","Y"),help="Split a visually inspected touching component horizontally at source Y; use with segmentation")
    p.add_argument("--bounds",type=Path,help="JSON object with x_edges/y_edges or boxes; optional manual boundaries")
    p.add_argument("--tab-box",type=int,nargs=4,help="Face crop in the first cell's source pixel coordinates")
    a=p.parse_args()
    if a.out.exists():
        raise SystemExit("Output exists; use a new directory to preserve prior results.")
    manifest=json.loads(a.manifest.read_text(encoding="utf-8-sig"))
    items=manifest["items"]
    if len(items)!=a.columns*a.rows:
        raise ValueError("Manifest count does not match grid")
    sheet=Image.open(a.sheet).convert("RGBA")
    if sheet.getchannel("A").getextrema()[0]==255:
        raise ValueError("Sheet has no transparency. Obtain a genuine alpha cutout first.")
    if a.bounds:
        custom=json.loads(a.bounds.read_text(encoding="utf-8-sig"))
        boxes=custom.get("boxes")
        if not boxes:
            xs,ys=custom["x_edges"],custom["y_edges"]
            boxes=[(xs[c],ys[r],xs[c+1],ys[r+1]) for r in range(a.rows) for c in range(a.columns)]
    else:
        xs=[round(sheet.width*c/a.columns) for c in range(a.columns+1)]
        ys=[round(sheet.height*r/a.rows) for r in range(a.rows+1)]
        boxes=[(xs[c],ys[r],xs[c+1],ys[r+1]) for r in range(a.rows) for c in range(a.columns)]
    if len(boxes)!=len(items):
        raise ValueError("Crop count mismatch")
    segmented=None
    if a.segment_components:
        import cv2
        import numpy as np
        raw=np.array(sheet)
        n,labels,stats,centers=cv2.connectedComponentsWithStats((raw[:,:,3]>128).astype("uint8"),8)
        for label,split_y in a.split_y:
            if label <= 0 or label >= n:
                raise ValueError("Invalid component label")
            part=(labels==label) & (np.arange(sheet.height)[:,None]>=split_y)
            if not part.any() or not ((labels==label) & ~part).any():
                raise ValueError("Split does not divide the selected component")
            labels[part]=n
            stats=np.vstack((stats,np.zeros((1,5),dtype=stats.dtype)))
            centers=np.vstack((centers,np.zeros((1,2),dtype=centers.dtype)))
            for current in (label,n):
                yy,xx=np.where(labels==current)
                stats[current]=[xx.min(),yy.min(),xx.max()-xx.min()+1,yy.max()-yy.min()+1,len(xx)]
                centers[current]=[xx.mean(),yy.mean()]
            n+=1
        ranked=sorted(range(1,n),key=lambda i:int(stats[i,4]),reverse=True)
        if len(ranked)<len(items):
            raise ValueError("Too few components; inspect sheet and use manual masks")
        anchors=ranked[:len(items)]
        slots={}
        for label in anchors:
            cx,cy=centers[label]
            col=min(a.columns-1,int(cx/sheet.width*a.columns))
            row=min(a.rows-1,int(cy/sheet.height*a.rows))
            slot=row*a.columns+col
            if slot in slots:
                raise ValueError("Ambiguous component assignment; inspect rather than guessing")
            slots[slot]=label
        if len(slots)!=len(items):
            raise ValueError("Missing grid slot")
        groups={slot:[label] for slot,label in slots.items()}
        for label in ranked[len(items):]:
            if stats[label,4]<12:
                continue
            slot=min(slots,key=lambda slot:float(((centers[label]-centers[slots[slot]])**2).sum()))
            groups[slot].append(label)
        segmented=[]
        boxes=[]
        kernel=np.ones((3,3),np.uint8)
        for slot in range(len(items)):
            mask=np.isin(labels,groups[slot]).astype("uint8")
            mask=cv2.dilate(mask,kernel,iterations=2)
            mask &= ((labels==0) | np.isin(labels,groups[slot])).astype("uint8")
            rgba=raw.copy()
            rgba[:,:,3]=np.where(mask & (raw[:,:,3]>=8),raw[:,:,3],0)
            image=Image.fromarray(rgba)
            bbox=image.getchannel("A").getbbox()
            if not bbox:
                raise ValueError("Empty component group")
            box=(max(0,bbox[0]-3),max(0,bbox[1]-3),min(sheet.width,bbox[2]+3),min(sheet.height,bbox[3]+3))
            boxes.append(box)
            segmented.append(image.crop(box))
    a.out.mkdir(parents=True)
    target=a.out/"stickers"
    target.mkdir()
    report=[]
    rendered=[]
    source_cells=[]
    for index,(item,box) in enumerate(zip(items,boxes)):
        source=segmented[index] if segmented is not None else sheet.crop(tuple(box))
        source_cells.append(source)
        alpha=source.getchannel("A")
        bbox=alpha.getbbox()
        if bbox is None:
            raise ValueError(f"Empty cell {item['id']}")
        edges=(alpha.crop((0,0,source.width,1)).getbbox() is not None,
               alpha.crop((0,source.height-1,source.width,source.height)).getbbox() is not None,
               alpha.crop((0,0,1,source.height)).getbbox() is not None,
               alpha.crop((source.width-1,0,source.width,source.height)).getbbox() is not None)
        final=fit(source,(370,320),10)
        blob,encoding=png_bytes(final,a.budget)
        name=f"{int(item['id']):02}.png"
        (target/name).write_bytes(blob)
        rendered.append((name,item["text"],final))
        report.append(dict(name=name,text=item["text"],source_box=box,
                           source_content_bbox=bbox,source_touches_edge=edges,
                           bytes=len(blob),encoding=encoding))
    for name,size,margin in (("main.png",(240,240),10),("tab.png",(96,74),5)):
        source=source_cells[0]
        if name=="tab.png" and a.tab_box:
            source=source.crop(tuple(a.tab_box))
        final=fit(source,size,margin)
        blob,encoding=png_bytes(final,a.budget)
        (target/name).write_bytes(blob)
        report.append(dict(name=name,bytes=len(blob),encoding=encoding))
    for row in report:
        f=target/row["name"]
        im=Image.open(f).convert("RGBA")
        expected=(240,240) if row["name"]=="main.png" else (96,74) if row["name"]=="tab.png" else (370,320)
        assert im.size==expected,(f,im.size)
        alpha=im.getchannel("A")
        assert alpha.getextrema()[0]==0 and alpha.getextrema()[1]>=250,(f,alpha.getextrema())
        assert all(alpha.getpixel(pt)==0 for pt in ((0,0),(im.width-1,0),(0,im.height-1),(im.width-1,im.height-1)))
        assert f.stat().st_size<=a.budget
        row.update(width=im.width,height=im.height,alpha_extrema=alpha.getextrema(),
                   transparent_corners=True,sha256=hashlib.sha256(f.read_bytes()).hexdigest())
    # Full-size final images on two different viewing backgrounds; label outside asset.
    for mode,bg in (("light",(245,245,245)),("dark",(40,44,50))):
        cw,ch=400,370
        board=Image.new("RGB",(a.columns*cw,a.rows*ch),bg)
        draw=ImageDraw.Draw(board)
        for n,(name,label,im) in enumerate(rendered):
            x=(n%a.columns)*cw+15;y=(n//a.columns)*ch+35
            if mode=="light":
                for yy in range(0,320,16):
                    for xx in range(0,370,16):
                        shade=(230,230,230) if (xx//16+yy//16)%2 else (250,250,250)
                        draw.rectangle((x+xx,y+yy,min(x+xx+15,x+369),min(y+yy+15,y+319)),fill=shade)
            board.paste(im,(x,y),im)
            draw.text((x,y-28),f"{n+1:02} {label}",font=font(18),fill=(20,20,20) if mode=="light" else (245,245,245))
        board.save(a.out/f"preview_{mode}.png")
    zip_path=a.out/"line_stickers_package.zip"
    with zipfile.ZipFile(zip_path,"w",compression=zipfile.ZIP_DEFLATED,compresslevel=9) as z:
        z.writestr("stickers/","")
        for row in report:
            z.write(target/row["name"],"stickers/"+row["name"])
    with zipfile.ZipFile(zip_path) as z:
        assert z.testzip() is None
        expected={"stickers/"}|{"stickers/"+r["name"] for r in report}
        assert set(z.namelist())==expected
        for row in report:
            assert hashlib.sha256(z.read("stickers/"+row["name"])).hexdigest()==row["sha256"]
    result=dict(source=str(a.sheet),source_size=sheet.size,byte_limit=a.budget,
                processing=dict(columns=a.columns,rows=a.rows,segment_components=a.segment_components,split_y=a.split_y,tab_box=a.tab_box),
                png_count=len(report),max_png_bytes=max(r["bytes"] for r in report),
                zip=str(zip_path),zip_bytes=zip_path.stat().st_size,zip_sha256=hashlib.sha256(zip_path.read_bytes()).hexdigest(),
                checks="Dimensions, byte limits, alpha, corner transparency, archive paths/CRC/hashes passed. Text/style require visual review.",
                files=report)
    (a.out/"validation.json").write_text(json.dumps(result,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print(json.dumps({k:v for k,v in result.items() if k!="files"},ensure_ascii=False,indent=2))
if __name__=="__main__":
    main()

