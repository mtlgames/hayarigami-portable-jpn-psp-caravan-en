"""Cold-boot the marker build and exercise the different text windows."""
import sys
from concurrent.futures import ThreadPoolExecutor

from paths import ROOT, BUILD
sys.path.append(str(ROOT/"tools/debug"))
import warp
import msgview
import insert
import iso9660
import archives

OUT = ROOT/"work/qa/markers"
ROUTES = {
    "menu_logic": [("list","6 select;40 -"),("select","6 down;20 -;6 circle;40 -"),("more","6 circle;40 -"),("back","6 cross;20 -"),("mode","6 square;40 -"),("next","6 circle;40 -")],
    "menu_name": [("alphabet","6 rtrigger;20 -;6 rtrigger;20 -"),("confirm","6 start;40 -")],
    "menu_db": [("entry","6 circle;90 -"),("scroll","400 down;45 -")],
    "menu_save": [("wait","260 -"),("continue","6 circle;120 -")],
    "title_load": [("wait","220 -"),("continue","6 circle;90 -")],
    "title_select": [("next","6 right;40 -")],
    "title_drama": [],
    "menu_main": [],
    "shortcut_menu": [],
    "menu_title_ask": [],
    "ep0_10041": [("prompt","200 -"),("next","6 circle;40 -")],
    "ep0_10001": [("second","6 circle;180 -"),("third","6 circle;120 -")],
    "title_option": [("change","6 up;25 -;6 circle;40 -"),("config","6 circle;40 -")],
    "title_sharing": [("send","6 circle;120 -"),("warning","100 -")],
    "backlog": [("show","6 circle;90 -;6 circle;80 -;6 square;20 -;6 up;50 -"),("log","6 left;40 -")],
    "panel": [("hint","45 -")],
    "longest": [("pick","6 right;12 -;"*8 + "6 down;12 -;"*4 + "10 -"),
                ("open","6 circle;90 -"),("end","970 down;40 -")],
    "profile": [("move","10 left;6 up;20 -"),("open","6 circle;60 -"),("detail","6 circle;60 -")],
    "registration": [("early","30 -"),("late","80 -")],
    "input": [("prompt","80 -")],
}


def story_bytes():
    with BUILD.open("rb") as f:
        for name, sector, length, _ in iso9660.listing(f):
            if name.endswith("/start.dat"):
                f.seek(2048*sector)
                return archives.unpack_start(f.read(length))["STORY.DAT"]
    raise ValueError("no start.dat")


def viewer():
    story = story_bytes()
    glyphs = "ABCDEFGHIJKLMNOPQRSTUVWXYZ\nabcdefghijklmnopqrstuvwxyz\n0123456789  " + "".join(map(chr,range(32,48))) + "\n:;<=>?@[\\]^_\x60{|}~"
    items = []
    for key, text in [("glyphs",glyphs),("rows","\n".join("Test "+str(i) for i in range(1,10)))]:
        blob = msgview.SYNTH_MSG_HDR + insert.message(text.replace("[","[5B]").replace("\n","[n]"),{})
        items.append((key,blob,False))
    _,_,msgs = msgview.index_story_messages(story)
    for key, off in [("diary",0x157600),("positioned",0xd288),("normal",0x7084),("choice",0x5704)]:
        marker = insert.latin(f"[{off:06X}]",wide=False,invert=True)
        _,_,start,end,choice = next(m for m in msgs if marker in story[m[2]:m[3]])
        if key=="diary":
            end = story.index(bytes.fromhex("ff04ce00"),start)+4
        if key=="positioned":
            end = story.index(bytes.fromhex("ff06c900"),story.index(marker,start))
        data = story[start:end]
        if key=="diary":
            data = data.replace(bytes.fromhex("ff06c9000f000000"),b"")
        items.append((key,data,choice))
    msgview.render_items(BUILD, OUT/"viewer", items, verify_distinct=True)


def scene(name):
    if name=="viewer":
        return viewer()
    def extra(run, cur):
        if name=="panel":
            warp.wbytes(run.ws,warp.BASE+0x146748,bytes([3,2]))
        if name=="ep0_10041":
            panel = warp.BASE + 0xa6340 + 0x9e270
            # The preceding scene normally slides the question panel up from y300.
            warp.w32(run.ws,panel+0x3fc,-200 & 0xffffffff)
        if name in ("registration","input"):
            story = story_bytes()
            if name=="registration":
                key = insert.latin("[005270]",wide=False,invert=True)
                _,_,start,end,_ = next(m for m in msgview.index_story_messages(story)[2] if key in story[m[2]:m[3]])
                data = story[start:end].replace(bytes.fromhex("ff0e7b05ea01"),bytes.fromhex("ff0e7b051301")) + msgview.WAIT_SUFFIX
            else:
                start = story.index(bytes.fromhex("e90308000501"))-2
                data = story[start:start+160]
            warp.wbytes(run.ws,warp.r32(run.ws,warp.STORY_PTR)+msgview.SCRATCH_OFF,msgview.CLEAR_PREFIX+data)
            warp.w32(run.ws,warp.CTX0+12,msgview.SCRATCH_OFF)
            warp.w32(run.ws,warp.CTX0+16,0)
            warp.w8(run.ws,warp.CTX0,1)
            warp.w8(run.ws,warp.CTX0+1,0)
        for shot, route in ROUTES[name]:
            if shot=="warning":
                cur,ok = warp.wait_ram(run,cur,warp.MAIN_MODE,0xffffffff,0x385,step=1)
                if not ok:
                    raise ValueError("missed game sharing")
                # Enter the game's WLAN-off warning without a wireless session.
                state = warp.BASE+0x147cf0
                cur,ok = warp.wait_ram(run,cur,state,255,1,step=1,max_frames=60)
                if not ok:
                    raise RuntimeError("missed WLAN check")
                warp.w8(run.ws,state,10)
            cur = warp.run_route(run,cur,route)
            run.shot(shot+".png")
    target = {"profile":"menu_logic","registration":"ep0_10001","input":"ep0_10001",
              "longest":"menu_db","backlog":"ep0_10001","panel":"ep0_10001"}.get(name,name)
    print(warp.run_scene(target,BUILD,OUT/name,after=extra)[1],flush=True)


if __name__ == "__main__":
    with ThreadPoolExecutor(2) as pool:
        jobs = [pool.submit(scene,name) for name in (sys.argv[1:] or ["viewer", *ROUTES])]
        for job in jobs:
            job.result()
