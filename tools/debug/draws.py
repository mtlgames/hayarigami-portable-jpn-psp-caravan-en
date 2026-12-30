"""Which code draws each string of a screen: break at queue_str from a warp state.

    draws.py IMAGE STATES SCENE[:ROUTE] [..]   prints caller, x, y, scale and the text, once per caller and text

The caller is queue_str's return address in BOOT.BIN (vaddr); a wrapper's own return address is read off its stack
(docs/re/text-engine.md)."""
import base64
import sys
from pathlib import Path

import warp
from paths import ROOT

BASE = 0x08804000
QUEUE_STR = BASE + 0x4A44
# queue_str's caller (vaddr after the jal) -> where that wrapper keeps its own return address on the stack, then the next
WRAPPERS = {0x8BD0: [0x2C, 0x20, 0], 0x8C80: [0x20]}


def main():
    iso, states, scenes = sys.argv[1], Path(sys.argv[2]), sys.argv[3:]
    for scene in scenes:
        scene, _, route = scene.partition(":")  # SCENE:ROUTE plays emu.py's route first
        run = warp.start_psp(iso, ROOT / "work/qa/draws" / scene, state=str(states / f"{scene}.ppst"))
        try:
            if route:
                warp.run_route(run, 0, route)
                run.shot(f"{scene}.png")
            run.ws.s.settimeout(10)
            call = run.ws.call
            call("cpu.breakpoint.add", address=QUEUE_STR)
            seen, hits = set(), 0
            while hits < 80:
                run.ws._send(1, b'{"event": "cpu.resume"}')  # no reply but the next stop
                try:
                    run.ws.wait("cpu.stepping")
                except TimeoutError:  # a screen that queues no text
                    break
                hits += 1

                def reg(name):
                    return next(value for category in call("cpu.getAllRegs")["categories"]
                                for label, value in zip(category["registerNames"], category["uintValues"])
                                if label == name)

                def read(address, size):
                    return base64.b64decode(call("memory.read", address=address, size=size)["base64"])

                def word(address):
                    return int.from_bytes(read(address, 4), "little")
                ra, sp, a0, a1 = reg("ra") - BASE, reg("sp"), reg("a0"), reg("a1")
                chain = [ra]  # then every return address on the stack: a word right after a jal
                stack = read(sp, 0x180)
                for i in range(0, len(stack), 4):
                    value = int.from_bytes(stack[i:i + 4], "little")
                    if BASE + 8 <= value < BASE + 0x65000 and not value & 3 and word(value - 8) >> 26 == 3:
                        chain.append(value - BASE)
                chain = chain[:5]
                try:
                    text = read(a0, 64).split(b"\0")[0].decode("cp932", "replace")
                except RuntimeError:
                    continue
                record = read(a1, 0x18)
                x, y = (int.from_bytes(record[i:i + 4], "little", signed=True) for i in (0, 4))
                key = (tuple(chain), text, x, y)
                if key not in seen:
                    seen.add(key)
                    print(scene, "<-".join(f"{c:x}" for c in chain), x, y, record[0x10:0x18].hex(), repr(text))
            sys.stdout.flush()
        finally:
            run.close()


if __name__ == "__main__":
    main()
