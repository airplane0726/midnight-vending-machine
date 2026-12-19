import unittest
from storyengine.buffer_preflight import ACCOUNT, CHANNELS, POSTS, Stop, normalize, preflight


class BufferPreflightTests(unittest.TestCase):
    def fake(self, wrong_account=False, wrong_channel=False, disconnected=False, loop=False):
        def read(q, v):
            if q == ACCOUNT:
                return {"account":{"id":"wrong" if wrong_account else "ac","organizations":[{"id":"org"}]}}
            if q == CHANNELS:
                return {"channels":[{"id":"bad" if wrong_channel else "ig","name":"@poco.midnight",
                    "service":"instagram","type":"business","isDisconnected":disconnected,"metadata":{}}]}
            if q != POSTS:
                raise AssertionError("Not a read query")
            after = v["after"]
            state = "sent" if after else "scheduled"
            more = not after or loop
            return {"posts":{"edges":[{"node":{"id":state,"channelId":"ig","status":state,
                "dueAt":None,"text":"My post" if after else "New episode","notificationStatus":None}}],
                "pageInfo":{"hasNextPage":more,"endCursor":"next" if more else None}}}
        return read

    def test_duplicate_on_second_page_does_not_leak_caption(self):
        out = preflight(self.fake(),"ac","org",{"poco.midnight":"ig"},normalize(" MY  POST "))
        self.assertEqual([p.get("possible_duplicate",False) for p in out["poco.midnight"]["posts"]],[False,True])
        self.assertNotIn("My post",repr(out))

    def test_inconsistent_state_never_returns_partial_results(self):
        for defect in ("wrong_account","wrong_channel","disconnected","loop"):
            with self.subTest(defect=defect), self.assertRaises(Stop):
                preflight(self.fake(**{defect:True}),"ac","org",{"poco.midnight":"ig"})
