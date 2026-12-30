"""Offline behavioral tests. Private dummy records only. No desktop or LINE access."""
import sys
sys.dont_write_bytecode = True
import copy
from datetime import datetime as DT, timedelta
from pathlib import Path
import hashlib
import json
import os
from random import Random
import tempfile
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor

from ledger import Ledger, phase
from manifest import parse, normalize, version, versions, revision, verify_selection, batches, targets, actions
from timing import zone, at, preview, next_due, validate, iso, UTC

TZ = 'Asia/Taipei'
K = {'kind': 'keep'}
F = {'kind': 'friend', 'name': '範例甲'}
G = {'kind': 'group', 'name': '範例乙'}
T = {'text': '明天 10:00 每月會議\n原文 🧳'}
S = {'share': {'source': K, 'type': 'file', 'match': '範例檔案.txt', 'when': '2026-12-20 06:15'}}
NOW = {'mode': 'now', 'tz': TZ}


def epoch(value, tz=TZ):
    return int(DT.fromisoformat(value).replace(tzinfo=zone(tz)).timestamp())


def doc(rule=None, dest=None, items=None):
    return copy.deepcopy(dict(id='example_001', targets=[K] if dest is None else dest,
                              items=[T] if items is None else items, schedule=rule or NOW))


def r(mode, **kw):
    return {'mode': mode, 'tz': TZ, **kw}


class Calendar(unittest.TestCase):
    base = epoch("2026-12-30 22:30:05")

    def times(self, rule, n=5):
        return [t[:19].replace("T", " ") for t in preview(rule, self.base, n)]

    def test_now_preserves_message(self):
        self.assertEqual(self.times(NOW), ["2026-12-30 22:30:05"])
        self.assertEqual(normalize(doc())['items'][0], T)

    def test_at_date(self):
        self.assertEqual(self.times(r('at', at='2027-01-01 00:00')), ['2027-01-01 00:00:00'])

    def test_time_today(self):
        self.assertEqual(self.times(r('at', at='23:59')), ['2026-12-30 23:59:00'])

    def test_current_minute(self):
        self.assertEqual(self.times(r('at', at='22:30')), ['2026-12-30 22:30:00'])

    def test_custom_dates_unique_sorted(self):
        x = r("dates",dates=["2028-02-29 17:00","2026-12-31 00:00:20",
                             "2028-02-29 17:00:00","2027-02-28 20:00"])
        self.assertEqual(self.times(x),["2026-12-31 00:00:20","2027-02-28 20:00:00",
                                      "2028-02-29 17:00:00"])

    def test_custom_dates_reject_incomplete(self):
        for values in ([],["23:00"],["2027-02-29 10:30"],["2027-02-01 12:30","16:30"],
                       [None],["2027-01-01"]):
            with self.subTest(dates=values), self.assertRaises(ValueError):
                self.times(r("dates",dates=values))
        for extra in (dict(start="2027-01-01"),dict(count=2),dict(through="2028-01-01")):
            with self.subTest(extra=extra), self.assertRaises(ValueError):
                self.times(r("dates",dates=["2027-01-02 09:00"],**extra))

    def test_custom_dates_dst(self):
        with self.assertRaises(ValueError):
            self.times(dict(mode="dates",tz="America/New_York",
                            dates=["2027-03-13 11:30","2027-03-14 02:30"]))

    def test_relative_cross_midnight(self):
        self.assertEqual(self.times(r('after', seconds=5400)), ['2026-12-31 00:00:05'])

    def test_previous_does_not_roll_over(self):
        with self.assertRaises(ValueError):
            self.times(r('at', at='22:29'))

    def test_invalid_fields(self):
        invalid = [
            '2027-02-29 00:00','2026-04-31 12:00','2027-13-01 00:00','2027-00-01 00:00',
            '2027-03-00 00:00','2027-05-01','24:00','22:60','21:00 AM','明天','9:3','23:00:60',
            ' 22:31','2026-12-30 22:29:59','23:59\n','１２:３０','2027-01-01 17:00:61'
        ]
        for x in invalid:
            with self.subTest(at=x), self.assertRaises(ValueError):
                self.times(r("at", at=x))

    def test_twice_daily_deduplicates_time(self):
        self.assertEqual(self.times(r('daily',times=['07:00','22:31','07:00:00'],count=3)),
                         ['2026-12-30 22:31:00','2026-12-31 07:00:00','2026-12-31 22:31:00'])

    def test_weekdays(self):
        self.assertEqual(self.times(r('weekly', weekdays=[1,3,5], times=['09:00'],count=3)),
                         ['2027-01-01 09:00:00','2027-01-04 09:00:00','2027-01-06 09:00:00'])

    def test_weekend_dates(self):
        self.assertEqual(self.times(r('weekly', weekdays=[6,7], times=['22:00'], count=2)),
                         ['2027-01-02 22:00:00','2027-01-03 22:00:00'])

    def test_end_inclusive(self):
        self.assertEqual(self.times(r('daily',start='2027-02-01',through='2027-02-02',times=['08:00'])),
                         ['2027-02-01 08:00:00','2027-02-02 08:00:00'])

    def test_month_31_skips_short(self):
        self.assertEqual(self.times(r('monthly',days=[31],times=['06:15'],count=3)),
                         ['2026-12-31 06:15:00','2027-01-31 06:15:00','2027-03-31 06:15:00'])

    def test_last_day_leap(self):
        x = r('monthly',days=[29,'last',31],times=['23:59'],start="2028-02-01",through="2028-03-31")
        self.assertEqual(self.times(x),['2028-02-29 23:59:00','2028-03-29 23:59:00','2028-03-31 23:59:00'])

    def test_century_nonleap(self):
        x = r('monthly',days=['last'],times=['00:00'],start="2100-02-01",count=1)
        self.assertEqual(self.times(x),['2100-02-28 00:00:00'])

    def test_interval_no_drift(self):
        x = r('interval',at='23:59:00',seconds=90,count=3)
        self.assertEqual(self.times(x),['2026-12-30 23:59:00','2026-12-31 00:00:30','2026-12-31 00:02:00'])

    def test_fixed_utc(self):
        self.assertEqual(iso(next_due(r('at',at='2026-12-31 07:30'),self.base)),
                         '2026-12-30T23:30:00+00:00')

    def test_dst_gap_and_fold(self):
        for stamp in ['2027-03-14 02:30','2027-11-07 01:30']:
            with self.subTest(stamp=stamp), self.assertRaises(ValueError):
                self.times({'mode':'at','at':stamp,'tz':'America/New_York'})

    def test_dst_wall_maintained(self):
        x={'mode':'daily','start':'2027-03-13','tz':'America/New_York','times':['09:00'],'count':2}
        self.assertEqual(preview(x,self.base),['2027-03-13T09:00:00-05:00','2027-03-14T09:00:00-04:00'])

    def test_bad_rules(self):
        for rule in [r('tomorrow'),r('at'),r('interval',at='23:00',seconds=-1),r('after',seconds=0),
                     r('now',seconds=5), r('weekly',weekdays=[0],times=['09:00']),
                     r('weekly',weekdays=[8],times=['09:00']),r('monthly',days=[32],times=['09:00']),
                     r('monthly',days=[0],times=['09:00']),r('daily',times=[]),
                     r('daily',times=['02:00'],count=True),r('after',seconds=1.2),
                     {'mode':'now','tz':'Unknown/Zone'},r('daily',times=['10:00'],start='2027-05-01',through='2027-03-01'),
                     r('daily',times=['10:00'],through='2025-01-01'),r('monthly',days=[31],times=['01:10'],start='2027-02-01',through='2027-02-28')]:
            with self.subTest(rule=rule), self.assertRaises(ValueError):
                self.times(rule)

    def test_rolling_calendar_reference(self):
        rng=Random(790)
        for _ in range(100):
            start=DT(2027,1,1,tzinfo=zone(TZ))+timedelta(days=rng.randrange(3000))
            fields=sorted(set(rng.sample(range(1,32),3)))
            expected=[(start+timedelta(days=i)).strftime('%Y-%m-%d 12:00:00')
                      for i in range(90) if (start+timedelta(days=i)).day in fields]
            rule=r('monthly',days=fields,times=['12:00'],start=str(start.date()),
                   through=str((start+timedelta(days=89)).date()))
            self.assertEqual(self.times(rule,10),expected[:10])


class Manifest(unittest.TestCase):
    def test_order_dedupe(self):
        self.assertEqual(normalize(doc(dest=[K,F,F,G,K]))['targets'],[K,F,G])

    def test_unicode_full_match_required(self):
        for bad in [[dict(kind='friend',name='Ａ'),dict(kind='group',name='a')],
                    [G,dict(G,hint='different')], [dict(kind='friend',name='左\u202e右')],
                    [dict(kind='group',name=' ')] , [dict(kind='keep',name='偽造名稱')]]:
            with self.subTest(targets=bad),self.assertRaises(ValueError):
                normalize(doc(dest=bad))

    def test_invalid_manifests(self):
        for x in [doc(items=[]), doc(dest=[]), doc(items=[T,T]),doc(items=[{'text':''}]),
                  doc(items=[{'file':'draft.txt'}]), doc(items=[{'text':'x','file':'a'}]),
                  doc(items=[{'share':{'match':'foo'}}]),dict(doc(),id='ab'),
                  dict(doc(),send_everyone=True),doc(items=[{'text':'\x00'}])]:
            with self.subTest(data=x),self.assertRaises(ValueError):
                normalize(x)

    def test_duplicate_json_keys(self):
        with self.assertRaises(ValueError):
            parse('{"targets":[],"targets":[{}]}')

    def test_invisible_lookalikes(self):
        for bad in ([dict(F,name="\u200b")], [F,dict(G,name="範\u200d例甲")],
                    [dict(G,name="範例\u2028甲")],[K,dict(F,name="Ｋｅｅｐ 筆記")],
                    [K,dict(G,name="Keep备忘录")], [K,dict(G,name="Keep\u200b Memo")]):
            with self.subTest(dest=bad), self.assertRaises(ValueError):
                normalize(doc(dest=bad))
        with self.assertRaises(ValueError):
            normalize(doc(items=[dict(text=" \u200c\u200d ")]))
        txt="👩‍💻 行程\n☀️"
        self.assertEqual(normalize(doc(items=[dict(text=txt)]))["items"][0]["text"],txt)

    def test_readback_body_and_source(self):
        p=normalize(doc(dest=[F,G],items=[T,S]))
        self.assertEqual(verify_selection(p,[1],[1],dict(targets=[F],items=[T])),"text")
        self.assertEqual(verify_selection(p,[2],[2,1],dict(targets=[G,F],items=[S])),"share")
        for actual in (dict(targets=[G],items=[T]), dict(targets=[F],items=[{"text":T["text"]+" "}]),
                       dict(targets=[F],items=[]),dict(targets=[F],items=[T],extra=1)):
            with self.subTest(action=actual),self.assertRaises(ValueError):
                verify_selection(p,[1],[1],actual)
        other=copy.deepcopy(S)
        other["share"]["when"]="2026-12-21 06:15"
        with self.assertRaises(ValueError):
            verify_selection(p,[2],[1],dict(targets=[F],items=[other]))

    def test_batch_boundaries(self):
        for n in [1,2,9,10,11,20,21,23,100]:
            groups=batches(n)
            self.assertEqual([i for g in groups for i in g],list(range(1,n+1)))
            self.assertTrue(all(1<=len(g)<=10 for g in groups))

    def test_one_item_many_chats_share(self):
        rows=[dict(kind='group',name=f'群{i}') for i in range(1,12)]
        job=normalize(doc(dest=rows,items=[S]))
        self.assertEqual(verify_selection(job,list([1]),list(range(1,11)),rows[:10]),'share')
        with self.assertRaises(ValueError):
            verify_selection(job,[1],list(range(1,12)),rows)

    def test_wrong_recipient(self):
        job=normalize(doc(dest=[F,G],items=[T,S]))
        for i,dest,obs in [([1],[1],[G]),([2],[1,2],[G,F]),([2],[1,2],[F]),
                           ([1],[1,2],[F,G]),([2],[1,1],[F,F]),([2],[0],[G]),
                           ([1,2],[1],[F]),([2],[1],[dict(F,name='範例甲二')])]:
            with self.subTest(i=i,d=dest),self.assertRaises(ValueError):
                verify_selection(job,i,dest,obs)



class Receipts(unittest.TestCase):
    def setUp(self):
        self.home=tempfile.TemporaryDirectory()
        self.addCleanup(self.home.cleanup)
        self.folder=Path(self.home.name)
        self.clock=epoch("2026-12-30 22:30:00")
        self.path=self.folder/'test.sqlite'
        self.db=Ledger(self.path,lambda:self.clock)
        self.addCleanup(lambda:self.db.close())
        self.job=normalize(doc())
        self.key=self.job['id']

    def setup_job(self, **kw):
        self.job=normalize(doc(**kw))
        return self.db.begin(self.job)

    def reserve(self, dest=None, items=None, slot=1, age=0, check=True):
        dest=dest or [1]
        t=self.db.reserve(self.job,slot,dest,items or [1],
                          [self.job["targets"][d-1] for d in dest],self.clock-age)
        if check:
            self.db.authorize_once(self.job,slot,t['token'])
        return t

    def finish(self, ticket, result="verified", **kw):
        return self.db.outcome(self.key,ticket['slot'],ticket['token'],result,
                               evidence='synthetic match only',**kw)

    def test_do_not_store_message_or_target(self):
        self.setup_job(dest=[F,G])
        self.finish(self.reserve())
        raw=self.path.read_bytes()
        for txt in [T['text'],F['name'],G['name'],'synthetic match only']:
            self.assertNotIn(txt.encode(),raw)

    def test_immediate_restart(self):
        self.setup_job()
        t=self.reserve()
        self.db.close()
        self.db=Ledger(self.path,lambda:self.clock)
        self.assertEqual(self.db.recover(self.key)['check_only'][0]['token'],t['token'])
        self.assertEqual(self.db.begin(self.job)['counts'],{'in_flight':1})
        with self.assertRaises(ValueError):
            self.reserve()
        self.finish(t)
        self.assertEqual(self.db.begin(self.job)['counts'],{'verified':1})
        with self.assertRaises(ValueError):
            self.reserve()

    def test_early_late_gate(self):
        job=self.setup_job(rule=r('after',seconds=60))
        self.assertEqual(job['wait_seconds'],60)
        with self.assertRaises(ValueError):
            self.reserve()
        self.clock+=60
        self.assertEqual(self.db.status(self.key)['phase'],'ready')
        with self.assertRaises(ValueError):
            self.reserve(age=1)
        self.clock+=60
        with self.assertRaises(ValueError):
            self.reserve()
        z=self.db.control(self.key,'advance',1)
        self.assertEqual(z['counts'],{'missed':1})
        self.assertEqual(z['phase'],'closed')

    def test_multiple_dates_expire_and_close(self):
        z=self.setup_job(rule=r("dates",dates=["2026-12-30 22:31:30","2026-12-30 22:29:00",
                                              "2026-12-30 22:30:10","2026-12-30 22:30:20"]))
        self.assertEqual(z["phase"],"expired")
        self.assertEqual(self.db.precheck(self.job)["actions"],[])
        z=self.db.control(self.key,"advance",1)
        self.assertEqual((z["wait_seconds"],z["until_exclusive"]),(10,"2026-12-30T22:30:20+08:00"))
        self.assertEqual(self.db.precheck(self.job)["actions"],[])
        self.clock+=10
        self.finish(self.reserve(slot=2))
        self.db.control(self.key,"advance",2)
        self.clock+=10
        self.finish(self.reserve(slot=3))
        self.db.control(self.key,"advance",3)
        self.clock+=70
        self.finish(self.reserve(slot=4))
        self.assertEqual(self.db.control(self.key,"advance",4)["counts"],{"missed":1,"verified":3})
        self.assertEqual(self.db.tasks(),[])

    def test_plan_excludes_prior_and_missing(self):
        p=self.folder/"測試 檔.txt"
        p.write_bytes(b"a")
        self.setup_job(dest=[K,F,G],items=[T,dict(file=str(p)),S])
        ck=lambda:self.db.precheck(self.job)["actions"]
        self.assertEqual(len(ck()),7)
        t=self.reserve()
        self.assertEqual(ck(),[])
        self.finish(t)
        t=self.reserve([1,3],[3])
        self.finish(t,"unknown",targets=[1])
        self.finish(t,targets=[3])
        p.write_bytes(b"b")
        self.assertEqual(ck(),[dict(method="text",targets=[2],items=[1]),
                               dict(method="text",targets=[3],items=[1]),
                               dict(method="share",targets=[2],items=[3])])
        self.db.control(self.key,"pause")
        self.assertEqual(ck(),[])
        self.db.control(self.key,"cancel")
        self.assertEqual(ck(),[])

    def test_file_picker_readback(self):
        paths=[self.folder/f"測試 {i}.txt" for i in range(3)]
        parts=[dict(file=str(f)) for f in paths]
        for i,p in enumerate(paths):
            p.write_text(str(i))
        self.setup_job(items=parts)
        for wrong in (parts[:1],parts[1:],parts[1::-1]):
            with self.subTest(got=wrong),self.assertRaises(ValueError):
                self.db.reserve(self.job,1,[1],[1,2],dict(targets=[K],items=wrong),self.clock)
        ticket=self.db.reserve(self.job,1,[1],[1,2],dict(targets=[K],items=parts[:2]),self.clock)
        self.db.authorize_once(self.job,1,ticket["token"])
        self.finish(ticket)
        self.assertEqual(self.db.precheck(self.job)["actions"],[dict(method="file",targets=[1],items=[3])])

    def test_scheduled_progress_between_rooms(self):
        # Model two destinations, two actions each, 96 seconds overall.
        p=self.folder/"驗證 檔.txt"
        p.write_bytes(b"test")
        z=self.setup_job(rule=r('at',at="22:30"),dest=[G,K],items=[T,dict(file=str(p))])
        self.assertEqual(z['until_exclusive'],"2026-12-30T22:31:00+08:00")
        start=self.clock
        for at_s,d,i in [(18,1,1),(55,1,2),(69,2,1),(96,2,2)]:
            self.clock=start+at_s
            self.assertEqual(self.db.precheck(self.job)['phase'],'ready')
            self.finish(self.reserve([d],[i]))
        self.assertEqual(self.db.control(self.key,'advance',1)['counts'],{'verified':4})

    def test_expired_batch_cannot_be_revived(self):
        self.setup_job(rule=r('at',at="22:30"),dest=[G,K])
        self.clock+=52
        t=self.reserve()
        self.clock+=9
        z=self.finish(t)
        self.assertEqual(z['phase'],'expired')
        self.assertFalse(self.db.precheck(self.job)['actions'])
        self.assertEqual(self.db.control(self.key,'advance',1)['counts'],{'verified':1,'missed':1})

    def test_single_share_cannot_multiply_budget(self):
        self.setup_job(rule=r('at',at="22:30"),dest=[G,K],items=[S,T])
        self.clock+=15
        t=self.reserve([1,2],[1])
        first=self.finish(t,targets=[1])
        self.clock+=20
        second=self.finish(t,targets=[2])
        self.assertEqual(first['until_exclusive'],"2026-12-30T22:31:15+08:00")
        self.assertEqual(first['until_exclusive'],second['until_exclusive'])
        self.clock+=40
        self.assertEqual(self.db.precheck(self.job)['phase'],'expired')

    def test_no_sliding_fixed_deadline(self):
        self.setup_job(rule=r("at",at="22:30",window=40),dest=[K,G])
        self.clock+=37
        z=self.finish(self.reserve())
        self.assertEqual(z['until_exclusive'],"2026-12-30T22:30:40+08:00")
        self.clock+=3
        with self.assertRaises(ValueError):
            self.reserve([2])

    def test_unresolved_action_never_adds_time(self):
        self.setup_job(rule=r("at",at="22:30"),dest=[K,G])
        self.clock+=37
        t=self.reserve()
        for state in ('unknown','not_sent'):
            z=self.finish(t,state)
            self.assertEqual(z['until_exclusive'],"2026-12-30T22:31:00+08:00")
        self.clock+=23
        self.assertFalse(self.db.precheck(self.job)['actions'])

    def test_renewal_stops_at_next_slot(self):
        self.setup_job(rule=r("interval",at="22:30",seconds=75,count=2),dest=[K,G])
        self.clock+=48
        z=self.finish(self.reserve())
        self.assertEqual(z['until_exclusive'],"2026-12-30T22:31:15+08:00")
        self.clock+=27
        self.assertEqual(self.db.precheck(self.job)['phase'],'expired')
        z=self.db.control(self.key,'advance',1)
        self.assertEqual((z['phase'],z['slot']),('ready',2))
        self.assertEqual(z['until_exclusive'],"2026-12-30T22:32:15+08:00")

    def test_boundary_of_through_date(self):
        self.clock=epoch('2026-12-30 23:59:35')
        z=self.setup_job(rule=r("daily",times=["23:59:35"],through="2026-12-30"),dest=[K,G])
        self.assertEqual(z['until_exclusive'],"2026-12-31T00:00:00+08:00")
        self.clock+=20
        z=self.finish(self.reserve())
        self.assertEqual(z['until_exclusive'],"2026-12-31T00:00:00+08:00")
        self.clock+=5
        self.assertEqual(self.db.precheck(self.job)['phase'],'expired')
        self.assertEqual(self.db.control(self.key,'advance',1)['phase'],'closed')

    def test_boundary_after_daylight_change(self):
        ny='America/New_York'
        self.clock=epoch("2027-03-14 00:00:00",ny)
        z=self.setup_job(rule=dict(mode="daily",times=["00:00"],tz=ny,through="2027-03-14",window=86400))
        self.assertEqual(z['until_exclusive'],"2027-03-15T00:00:00-04:00")
        self.clock+=23*3600
        self.assertEqual(self.db.status(self.key)['phase'],'expired')

    def test_delay_anchor_stable(self):
        self.setup_job(rule=r('after',seconds=120))
        self.clock+=79
        self.assertEqual(self.db.begin(self.job)['wait_seconds'],41)

    def test_job_id_content_conflict(self):
        self.setup_job()
        for change in [dict(items=[{'text':'different'}]),dict(dest=[G]),dict(rule=r('at',at='23:00'))]:
            with self.subTest(change=change),self.assertRaises(ValueError):
                self.db.begin(normalize(doc(**change)))

    def test_unknown_stays_blocked(self):
        self.setup_job()
        t=self.reserve()
        self.finish(t,'unknown')
        with self.assertRaises(ValueError):
            self.reserve()
        with self.assertRaises(ValueError):
            self.db.control(self.key,'advance',1)
        self.finish(t)
        self.assertEqual(self.db.control(self.key,'advance',1)['counts'],{'verified':1})

    def test_not_sent_needs_evidence_and_new_ticket(self):
        self.setup_job()
        t=self.reserve()
        with self.assertRaises(ValueError):
            self.db.outcome(self.key,1,t['token'],'not_sent')
        self.finish(t,'not_sent')
        fresh=self.reserve()
        self.assertNotEqual(fresh['token'],t['token'])
        with self.assertRaises(ValueError):
            self.finish(t)
        self.finish(fresh)

    def test_pause_and_cancel(self):
        self.setup_job(dest=[F,G])
        t=self.reserve()
        self.finish(t)
        self.db.control(self.key,'pause')
        with self.assertRaises(ValueError):
            self.reserve([2])
        self.db.control(self.key,'resume')
        state=self.db.control(self.key,'cancel')
        self.assertEqual(state['counts'],{'verified':1,'cancelled':1})
        with self.assertRaises(ValueError):
            self.reserve([2])
        with self.assertRaises(ValueError):
            self.db.control(self.key,'resume')

    def test_cancel_during_check(self):
        self.setup_job(dest=[F,G])
        t=self.reserve()
        self.db.control(self.key,'cancel')
        state=self.finish(t,'not_sent')
        self.assertEqual(state['counts'],{'cancelled':2})

    def test_stale_future_sample(self):
        self.setup_job()
        self.clock+=60
        for sec in [31,30,-3]:
            with self.subTest(age=sec),self.assertRaises(ValueError):
                self.reserve(age=sec)
        self.finish(self.reserve(age=2))

    def test_preview_revision_rejects_shared_file_replacement_before_begin(self):
        f=self.folder/'行程 正式版.txt'
        f.write_bytes(b"0123")
        job=normalize(doc(items=[T,dict(file=str(f))]))
        job['preview_revision']=revision(job,versions(job))
        f.write_bytes(b"0124")
        with self.assertRaises(ValueError):
            self.db.begin(job)
        self.assertFalse(self.db.tasks())
        f.write_bytes(b"0123")
        self.assertEqual(self.db.begin(job)['counts'],{'pending':2})

    def test_preview_revision_compares_all_inputs(self):
        p=normalize(doc(dest=[G,F],items=[T,S]))
        p['preview_revision']=revision(p,versions(p))
        for change in [dict(id='example_002'),dict(targets=[F,G]),dict(targets=[K]),
                       dict(items=[S,T]),dict(items=[dict(text=T['text']+"。"),S]),
                       dict(schedule=r('after',seconds=90))]:
            with self.subTest(change=change),self.assertRaises(ValueError):
                self.db.begin(normalize(dict(p,**change)))
        self.assertFalse(self.db.tasks())

    def test_preview_revision_is_stable_across_key_order_and_duplicated_targets(self):
        job=normalize(doc(dest=[K,G,K]))
        rev=revision(job,versions(job))
        raw=dict(reversed(list(doc(dest=[K,G]).items())))
        restored=normalize(parse(json.dumps(dict(raw,preview_revision=rev))))
        self.assertEqual(revision(restored,versions(restored)),rev)
        self.assertEqual(self.db.begin(restored)['counts'],{'pending':2})
        self.assertEqual(self.db.precheck(restored)['phase'],'ready')

    def test_preview_invalid_revision_blocked(self):
        for value in [None,True,0,'','a'*63,'a'*64+' ','X'*64,{},[]]:
            with self.subTest(value=value),self.assertRaises(ValueError):
                normalize(dict(doc(),preview_revision=value))

    def test_preview_version_bound_on_recovery(self):
        p=normalize(doc())
        signed=dict(p,preview_revision=revision(p,versions(p)))
        self.db.begin(signed)
        self.db.close()
        self.db=Ledger(self.path,lambda:self.clock)
        with self.assertRaises(ValueError):
            self.db.precheck(p)
        self.assertEqual(len(self.db.precheck(signed)['actions']),1)

    def test_changed_file_same_size(self):
        f=self.folder/'行程 空格版.txt'
        f.write_bytes(b"1234")
        self.setup_job(items=[{'file':str(f)},T])
        f.write_bytes(b"1235")
        self.assertEqual(self.db.precheck(self.job)['blocked_files'],[1])
        with self.assertRaises(ValueError):
            self.reserve()
        self.finish(self.reserve(items=[2]))
        f.unlink()
        self.assertEqual(self.db.precheck(self.job)['blocked_files'],[1])
        with self.assertRaises(ValueError):
            self.reserve()
        self.assertEqual(self.db.control(self.key,'skip',1,items=[1])['counts'],{'verified':1,'skipped':1})

    def test_missing_zero_and_directory(self):
        empty=self.folder/'empty.txt'
        empty.touch()
        for p in [empty,self.folder,self.folder/'absent.pdf']:
            with self.subTest(p=p),self.assertRaises(ValueError):
                version(str(p))

    def test_mixed_files_one_dialog(self):
        parts=[]
        for name in ['附件 1.txt','檔案 2.zip']:
            f=self.folder/name
            f.write_text(name,encoding='utf8')
            parts.append({'file':str(f)})
        self.setup_job(items=parts)
        t=self.reserve(items=[1,2])
        self.finish(t,items=[1])
        self.finish(t,'unknown',items=[2])
        self.assertEqual(self.db.status(self.key)['counts'],{'verified':1,'unknown':1})

    def test_multiple_folder_guard(self):
        sub=self.folder/'other'
        sub.mkdir()
        a,b=self.folder/'A.txt',sub/'B.txt'
        for f in [a,b]:
            f.write_text('synthetic')
        self.setup_job(items=[{'file':str(a)},{'file':str(b)}])
        with self.assertRaises(ValueError):
            self.reserve(items=[1,2])

    def test_duplicate_names_different_paths(self):
        sub=self.folder/'other'
        sub.mkdir()
        a,b=self.folder/'A.txt',sub/'A.txt'
        for f in [a,b]:
            f.write_text('synthetic')
        with self.assertRaises(ValueError):
            self.setup_job(items=[{'file':str(a)},{'file':str(b)}])

    def test_share_partial_rollback(self):
        self.setup_job(dest=[K,F,G],items=[S])
        t=self.reserve([2])
        self.finish(t)
        with self.assertRaises(ValueError):
            self.reserve([1,2])
        self.assertEqual(self.db.status(self.key)['counts'],{'verified':1,'pending':2})
        q=self.reserve([1,3])
        self.finish(q,targets=[1])
        self.finish(q,'unknown',targets=[3])
        self.assertEqual(self.db.status(self.key)['counts'],{'verified':2,'unknown':1})
        with self.assertRaises(ValueError):
            self.reserve([3])

    def test_recurring_advance(self):
        self.setup_job(rule=r('interval',at="22:30",seconds=90,count=2))
        self.finish(self.reserve())
        self.clock+=55
        z=self.db.control(self.key,'advance',1)
        self.assertEqual(z['wait_seconds'],35)
        self.clock+=35
        with self.assertRaises(ValueError):
            self.reserve(slot=1)
        self.finish(self.reserve(slot=2))
        z=self.db.control(self.key,'advance',2)
        self.assertEqual(z['phase'],'closed')
        self.assertEqual(z['counts'],{'verified':2})

    def test_overlap_deadline(self):
        self.setup_job(rule=r('interval',at="22:30",seconds=20,count=2,window=80))
        self.clock+=20
        with self.assertRaises(ValueError):
            self.reserve()
        self.db.control(self.key,'advance',1)
        self.finish(self.reserve(slot=2))
        self.assertEqual(self.db.status(self.key)['counts'],{'missed':1,'verified':1})

    def test_concurrent_reservation(self):
        self.setup_job()
        sync=threading.Barrier(2)
        def run(_):
            db=Ledger(self.path,lambda:self.clock)
            try:
                sync.wait(timeout=5)
                db.reserve(self.job,1,[1],[1],[K],self.clock)
                return True
            except ValueError:
                return False
            finally:
                db.close()
        with ThreadPoolExecutor(2) as pool:
            self.assertEqual(sorted(pool.map(run,range(2))),[False,True])


    def test_check_twice_blocked(self):
        self.setup_job()
        t=self.reserve(check=False)
        q=self.db.authorize_once(self.job,1,t['token'])
        self.assertEqual(q['rows'],[{'dest':1,'item':1}])
        with self.assertRaises(ValueError):
            self.db.authorize_once(self.job,1,t['token'])
        self.finish(t)

    def test_check_expired(self):
        self.setup_job()
        t=self.reserve(check=False)
        self.clock+=31
        with self.assertRaises(ValueError):
            self.db.authorize_once(self.job,1,t['token'])
        self.assertEqual(len(self.db.recover(self.key)['check_only']),1)

    def test_paused_between_reserve_and_check(self):
        self.setup_job()
        t=self.reserve(check=False)
        self.db.control(self.key,'pause')
        self.db.control(self.key,'resume')
        with self.assertRaises(ValueError):
            self.db.authorize_once(self.job,1,t['token'])

    def test_cancelled_between_reserve_and_check(self):
        self.setup_job()
        t=self.reserve(check=False)
        self.db.control(self.key,'cancel')
        with self.assertRaises(ValueError):
            self.db.authorize_once(self.job,1,t['token'])
        self.assertEqual(self.db.tasks()[0]['phase'],'cancelled')

    def test_pending_work_listing(self):
        self.setup_job()
        self.assertEqual(self.db.tasks()[0]['id'],self.key)
        self.finish(self.reserve())
        self.db.control(self.key,'advance',1)
        self.assertEqual(self.db.tasks(),[])

    def test_changed_after_reserve(self):
        p=self.folder/'後改.txt'
        p.write_bytes(b'123')
        self.setup_job(items=[{'file':str(p)}])
        t=self.reserve(check=False)
        p.write_bytes(b'124')
        with self.assertRaises(ValueError):
            self.db.authorize_once(self.job,1,t['token'])

    def test_same_desktop_second_job_conflict(self):
        self.setup_job()
        t=self.reserve()
        alt=dict(normalize(doc(dest=[G])),id='example_002')
        self.db.begin(alt)
        with self.assertRaises(ValueError):
            self.db.reserve(alt,1,[1],[1],[G],self.clock)
        self.finish(t)
        self.db.reserve(alt,1,[1],[1],[G],self.clock)

    def test_relative_no_fractional_early(self):
        self.clock+=0.9
        self.setup_job(rule=r("after",seconds=10))
        self.clock+=9.99
        self.assertEqual(self.db.status(self.key)['phase'],'early')
        self.clock+=1
        self.assertEqual(self.db.status(self.key)['phase'],'ready')

    def test_unchecked_cannot_be_marked_verified(self):
        self.setup_job()
        t=self.reserve(check=False)
        with self.assertRaises(ValueError):
            self.finish(t)
        self.db.control(self.key, 'cancel')
        with self.assertRaises(ValueError):
            self.finish(t)
        self.finish(t,'not_sent')

    def test_submitted_then_cancel_reconcile_only(self):
        self.setup_job(dest=[F,G])
        t=self.reserve()
        self.db.control(self.key,'cancel')
        self.assertEqual(self.finish(t)['counts'],{'verified':1,'cancelled':1})



class PinnedWindows(unittest.TestCase):
    def setUp(self):
        self.rule=r('weekly',weekdays=[1,3,5],times=['08:00'],start='2027-01-04',count=3)
        self.expected=['2027-01-04T08:00:00+08:00','2027-01-06T08:00:00+08:00',
                       '2027-01-08T08:00:00+08:00']

    def test_anchored_start_unchanged(self):
        for stamp in ['2026-12-31 17:00','2027-01-04 08:00:01','2027-01-04 08:00:59',
                      '2027-01-04 08:01','2027-01-10 00:00','2028-01-10 00:00']:
            with self.subTest(t=stamp):
                self.assertEqual(preview(self.rule,epoch(stamp)),self.expected)

    def test_no_start_current_minute(self):
        rule=r('daily',times=['08:00'],count=1)
        self.assertEqual(preview(rule,epoch("2027-01-04 08:00:59")),[self.expected[0]])
        self.assertEqual(preview(rule,epoch("2027-01-04 08:01:00")),['2027-01-05T08:00:00+08:00'])

    def test_unanchored_second_precision(self):
        rule=r('weekly',weekdays=[1,3],times=['08:00:10'],count=1)
        self.assertEqual(preview(rule,epoch("2027-01-04 08:00:11")),['2027-01-06T08:00:10+08:00'])

    def test_pinned_ledger_missed(self):
        with tempfile.TemporaryDirectory() as home:
            t=epoch('2027-01-10 00:00')
            db=Ledger(Path(home)/'db',lambda:t)
            try:
                j=normalize(doc(rule=self.rule))
                z=db.begin(j)
                for i in range(3):
                    self.assertEqual((z['slot'],z['phase'],z['due']),(i+1,'expired',self.expected[i]))
                    with self.assertRaises(ValueError):
                        db.reserve(j,i+1,[1],[1],[K],t)
                    z=db.control(j['id'],'advance',i+1)
                self.assertEqual((z['phase'],z['counts']),('closed',{'missed':3}))
            finally:
                db.close()

    def test_pinned_current_window(self):
        with tempfile.TemporaryDirectory() as home:
            t=epoch('2027-01-04 08:00:01')
            db=Ledger(Path(home)/'db',lambda:t)
            try:
                j=normalize(doc(rule=self.rule))
                z=db.begin(j)
                self.assertEqual((z['phase'],z['due']),('ready',self.expected[0]))
                q=db.reserve(j,1,[1],[1],[K],t)
                db.authorize_once(j,1,q['token'])
                db.outcome(j['id'],1,q['token'],'verified',evidence='synthetic')
                self.assertEqual(db.control(j['id'],'advance',1)['due'],self.expected[1])
            finally:
                db.close()



class SimulatedDelivery(unittest.TestCase):
    def test_twenty_one_destinations_mixed_repeated(self):
        """Two slots, two direct items and two native shares. Synthetic targets only."""
        with tempfile.TemporaryDirectory() as home:
            root=Path(home)
            attachment=root/'測試 附件.txt'
            attachment.write_text('識別文字與標點。',encoding='utf8')
            dest=[dict(kind="friend" if i%2 else "group", name=f"測試目標 {i}") for i in range(21)]
            parts=[T,{'file':str(attachment)},S,{'share':{'type':'text','source':K,'match':'集合說明',
                                                            'when':'2026-12-01 09:32'}}]
            p=normalize(doc(rule=r('daily',times=['08:00','17:30'],count=2),
                            dest=dest+[dest[2],dest[4]],items=parts))
            tick=epoch('2027-02-02 07:55')
            db=Ledger(root/'seq.db',lambda:tick)
            receipts=set()
            try:
                state=db.begin(p)
                self.assertEqual(state['counts'],{'pending':84})
                for slot in [1,2]:
                    tick+=state['wait_seconds']
                    for i in (1,2,3,4):
                        for ids in batches(21,1 if i<3 else 10):
                            observed=[dest[j-1] for j in ids]
                            ticket=db.reserve(p,slot,ids,[i],observed,tick)
                            self.assertNotIn(ticket['token'],receipts)
                            receipts.add(ticket['token'])
                            ready=db.authorize_once(p,slot,ticket['token'])
                            self.assertEqual([a['dest'] for a in ready['rows']],ids)
                            for j in ids:
                                db.outcome(p['id'],slot,ticket['token'],'verified',targets=[j],
                                           evidence=f"synthetic {slot}-{j}-{i}")
                            with self.assertRaises(ValueError):
                                db.reserve(p,slot,ids,[i],observed,tick)
                    state=db.control(p['id'],'advance',slot)
                self.assertEqual(state['counts'],{'verified':168})
                self.assertEqual(len(receipts),96)
                self.assertEqual(db.tasks(),[])
            finally:
                db.close()

    def test_fixed_job_with_partial_cancel(self):
        with tempfile.TemporaryDirectory() as home:
            db=Ledger(Path(home)/'seq.db',lambda:epoch("2027-06-01 10:15"))
            try:
                p=normalize(doc(rule=r('weekly',weekdays=[2],times=['10:15'],count=3),
                                dest=[F,G],items=[T,S]))
                db.begin(p)
                db.control(p['id'],'skip',1,targets=[1],items=[2])
                z=db.control(p['id'],'cancel')
                self.assertEqual(z['counts'],{'skipped':1,'cancelled':3})
                self.assertEqual(z['phase'],'cancelled')
                self.assertEqual(db.tasks(),[])
            finally:
                db.close()

class PlanActions(unittest.TestCase):
    def test_repeated_shares_direct_order(self):
        with tempfile.TemporaryDirectory() as d:
            fn=lambda name:dict(file=str(Path(d)/name))
            rows=[dict(G,name=f"群組 {i}") for i in range(21)]
            parts=[T,fn("a.txt"),fn("b.txt"),fn("v/c.txt"),S,fn("d.txt"),
                   {"share":dict(S["share"],type="text",match="範例")},dict(text="完畢")]
            p=normalize(doc(dest=rows,items=parts))
            plan=actions(p)
            self.assertEqual(len(plan),21*5+2*3)
            self.assertEqual([len(a['targets']) for a in plan if a["method"]=="share"],[10,10,1]*2)
            for a in plan:
                obs=dict(targets=[rows[i-1] for i in a['targets']],items=[parts[i-1] for i in a['items']])
                self.assertEqual(verify_selection(p,a['items'],a['targets'],obs),a['method'])
            for i in range(1,len(rows)+1):
                order=[j for a in plan if i in a["targets"] for j in a["items"]]
                self.assertEqual(order,list(range(1,len(parts)+1)))

    def test_partial_random_actions(self):
        rng=Random(20261230)
        with tempfile.TemporaryDirectory() as d:
            rows=[dict(G,name=f"群 {i}") for i in range(35)]
            parts=[T,S,{"share":dict(S["share"],type="text",match="範例")},
                   *(dict(file=str(Path(d)/f"{i}.txt")) for i in range(5))]
            p=normalize(doc(dest=rows,items=parts))
            for _ in range(35):
                status=[dict(dest=i,item=j,state=rng.choice(["pending","verified","skipped","unknown","pending"]))
                        for i in range(1,36) for j in range(1,9)]
                blocked=rng.sample(range(4,9),2)
                out=actions(p,status,blocked)
                got=[(i,j) for a in out for i in a["targets"] for j in a["items"]]
                want=[(k['dest'],k['item']) for k in status if k["state"]=="pending" and k["item"] not in blocked]
                self.assertEqual(sorted(got),sorted(want))
                self.assertEqual(len(got),len(set(got)))
                for i in range(1,36):
                    self.assertEqual([j for row,j in got if i==row],[j for row,j in want if i==row])

if __name__=='__main__':
    unittest.main(verbosity=2)
