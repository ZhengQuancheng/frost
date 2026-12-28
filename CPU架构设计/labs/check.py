"""《CPU架构设计》离线复核。在 labs 目录下运行 python3 -B check.py。"""
import csv
import itertools as it
import random
import unittest

import align
import analyze as log
import arithmetic as alu
import branch
import cache
import commit
import decode
import issue
import memory
import rename
import schedule
import sv39
import sweep


class Examples(unittest.TestCase):
    def test01(self):
        """发射表中的每条指令都有位置、操作数和部件"""
        self.assertEqual(schedule.verify(schedule.inorder()), 16)
        self.assertEqual(schedule.verify(schedule.EXAMPLE), 8)
        with self.assertRaises(ValueError):
            schedule.verify(schedule.EXAMPLE, 5)

    def test02(self):
        """单组淘汰次序与跨体访问"""
        rows = list(cache.trace("ABCDAECB"))
        self.assertEqual([r[2] for r in rows[5][1]], ["B", "C"])
        self.assertEqual([sum(not pair[i][0] for _, pair in rows) for i in range(2)], [6, 7])
        self.assertEqual(cache.banks(31, 3), [3, 0])
        for v in range(2**15):
            tag, index, offset = cache.split(v)
            self.assertEqual((tag << 12) + (index << 6) + offset, v)
            self.assertEqual(index, (v >> 6) & 63)

    def test03(self):
        """Sv39、规范地址、超级页对齐、MXR、SUM 和 A/D"""
        m = sv39.SAMPLE.copy()
        self.assertEqual(sv39.walk(m, 0x1000, "x"), 0x80001000)
        self.assertEqual(sv39.walk(m, 0x8000, "w"), 0x80038000)
        history = []
        self.assertEqual(sv39.walk(m, 0x4ff4, log=history), 0x80024ff4)
        self.assertEqual([e[2] for e in history], [0x80010000, 0x80011000, 0x80012020])
        for addr, op in ((1 << 38, "r"), (0x5000, "r"), (0x4ffc, "w"), (0x8000, "x")):
            self.assertRaises(sv39.PageFault, sv39.walk, m, addr, op)
        self.assertRaises(sv39.AccessFault, sv39.walk, {}, 0)
        m[0x80012028] = sv39.NEW_PTE
        self.assertEqual(sv39.walk(m, 0x5000), 0x80025000)
        m[0x80012028] = 0x59  # V、X、U、A
        self.assertRaises(sv39.PageFault, sv39.walk, m, 0x5000, "x", sum_enabled=True)
        self.assertRaises(sv39.PageFault, sv39.walk, m, 0x5000, mxr=True)
        self.assertEqual(sv39.walk(m, 0x5001, mxr=True, sum_enabled=True), 1)
        self.assertEqual(sv39.walk(m, 0x5002, "x", "U"), 2)
        m[sv39.ROOT] = 0x200000c7
        self.assertEqual(sv39.walk(m, 0x12345678), 0x92345678)
        for pte in (0x200004c7, 0x20000047, 0x20000087, 0x200000c5, 0x200000d1, (1 << 55) | 0xc7):
            m[sv39.ROOT] = pte
            self.assertRaises(sv39.PageFault, sv39.walk, m, 0x12345678, "w")

    def test04(self):
        """式（4.1）与直接分组异或对算，复核 NNT 的五种预测"""
        n = 0
        for length, k in it.product((2, 4, 8, 9, 10, 11, 12), range(2, 7)):
            for old in range(1 << length):
                h = branch.fold(old, k)
                rotate = ((h << 1) & ((1 << k) - 1)) | (h >> (k-1))
                remove = (old >> (length-1)) << (length % k)
                for bit in (0, 1):
                    new = (2 * old + bit) % (1 << length)
                    self.assertEqual(rotate ^ remove ^ bit, branch.fold(new, k))
                    n += 1
        self.assertEqual(n, 79560)
        trials = list(branch.experiment("NNT"*4))
        self.assertEqual([sum(v[i] != a for _, _, a, _, v in trials) for i in range(5)],
                         [4, 7, 4, 2, 2])
        self.assertEqual([j for j, r, a, _, _ in trials if r.pred != a], [3, 6])
        self.assertEqual(branch.sat(0, False), 0)
        self.assertEqual(branch.sat(3, True), 3)

    def test05(self):
        """重组立即数，用七条机器字逐步解释三种输入"""
        self.assertEqual([decode.decode(w).imm for w in decode.WORDS],
                         [0, 4, 12, None, -16, 0, 0])
        for case, (count, total, out) in enumerate([(15, 5, 5), (15, 8, decode.MASK), (20, 8, 8)]):
            trace, regs, result, faults = decode.run(case)
            self.assertEqual((len(trace), regs[0], regs[12], result), (count, 0, total, out))
            self.assertEqual(len(faults), int(case > 0))
            if faults:
                pc, addr, r, original = faults[0]
                self.assertEqual((pc, addr, r[5], r[10], r[12], original),
                                 (0x1000, 0x5000, 3, 0x5000, 8, decode.MASK))

    def test06(self):
        """六条指令，枚举所有长短组合和输入分段。另查跨页故障和旧响应"""
        n = 0
        for lengths in it.product((1, 2), repeat=6):
            parcels, expected = [], []
            for length in lengths:
                expected.append(align.Word(0x1800 + 2*len(parcels),
                                           0x22830113 if length == 2 else 1, length))
                parcels += [0x0113, 0x2283] if length == 2 else [1]
            for mask in range(1 << (len(parcels)-1)):
                u, received, start = align.Aligner(0x1800), [], 0
                for j in range(len(parcels)):
                    if (mask >> j) & 1 or j == len(parcels)-1:
                        self.assertEqual(u.feed(0, 0x1800 + 2*start, parcels[start:j+1]), "接收")
                        start = j+1
                        while offered := u.peek():
                            received.extend(u.pop(len(offered)))
                self.assertEqual((received, len(u.q)), (expected, 0))
                n += 1
        self.assertEqual(n, 23328)
        u.redirect(0x1ffe)
        self.assertEqual(u.feed(u.epoch-1, 0x1ffe, [1]), "丢弃旧响应")
        u.feed(u.epoch, 0x1ffe, [0x2283, None])
        self.assertEqual(u.pop(1), [align.Word(0x1ffe, None, 2, 0x2000)])
        self.assertEqual(align.admit([{"r": 1}, {"r": 1}], {"r": 1}), (1, {"r": 0}))

    def test07(self):
        """检查点与倒序撤销，批内旁路与逐条改名"""
        u = rename.Rename()
        for name in "A1 B1 C1 D1 E1 A2 B2 C2 D2 E2 A3 B3 C3".split():
            c3 = u.add(name)
        u.commit()
        self.assertEqual(u.add("D3").new, 5)
        for name in ("E3", "A4", "B4"):
            u.add(name)
        u.recover(c3)
        self.assertEqual(u.free, {5, *range(40, 48)})
        self.assertEqual(u.add("F").src, (11, 37))
        g = random.Random(13713)
        a, b = rename.Rename(), rename.Rename()
        for i in range(10000):
            r = g.random()
            if r < .018:
                a.flush()
                b.flush()
            elif a.cps and r < .155:
                j = g.randrange(len(a.cps))
                a.recover(a.cps[j].entry, "checkpoint")
                b.recover(b.cps[j].entry, "walk")
            elif a.rob and (not a.free or r < .42):
                self.assertEqual(a.commit(), b.commit())
            else:
                inst = (str(i), (g.randrange(32), g.randrange(32)), g.randrange(32), g.random() < .24)
                self.assertEqual(a.rename(*inst), b.rename(*inst))
            self.assertEqual((a.spec, a.committed, a.free, a.rob, a.cps),
                             (b.spec, b.committed, b.free, b.rob, b.cps))
        g = random.Random(1213)
        for _ in range(8000):
            u = rename.Rename()
            group = [(str(i), (g.randrange(8), g.randrange(8)), g.randrange(8))
                     for i in range(1 + g.randrange(8))]
            combined = rename.parallel(u.spec.copy(), u.free.copy(), group)
            for inst in group:
                u.rename(*inst)
            self.assertEqual(combined, (u.rob, u.spec, u.free))

    def test08(self):
        """按年龄贪心与穷举最短发射表"""
        for latency, greedy, minimum in [(4, 11, 9), (5, 10, 10)]:
            table = [" ".join(r.chosen) for r in issue.trace(size=5, load=latency)]
            self.assertEqual(schedule.verify(table, latency), greedy)
            self.assertEqual(schedule.verify(issue.optimum(5, latency), latency), minimum)
        for n, lag, policy in it.product((1, 5, 9, 15), (0, 1), ("oldest", "reverse", "chain")):
            table = [" ".join(r.chosen) for r in issue.trace(n, policy=policy, lag=lag)]
            schedule.verify(table)
        for order in it.permutations(range(4)):
            age = [[order.index(a) < order.index(b) for b in range(4)] for a in range(4)]
            for ready in it.product((False, True), repeat=4):
                self.assertEqual(issue.eligible_matrix(age, ready), [a for a in order if ready[a]][:1])

    def test09a(self):
        """遍历全部 8 位加减乘除操作数和 12 288 个舍入例子"""
        for x, y in it.product(range(256), repeat=2):
            self.assertEqual(alu.prefix(x, y, 8)[:2], ((x+y) & 255, (x+y) >> 8))
            self.assertEqual(alu.prefix(x, ~y, 8, 1)[:2], ((x-y) & 255, int(x >= y)))
            a, b = (v if v < 128 else v-256 for v in (x, y))
            self.assertEqual(alu.booth(x, y, 8)[0], a*b)
            self.assertEqual(alu.divide(x, y, 8, False)[:2], divmod(x, y) if y else (255, x))
            # 对 8 位输入，浮点精度足以用 int 截取向零的商。
            q = int(a/b) if b else -1
            self.assertEqual(alu.divide(x, y, 8)[:2], (q & 255, (a-q*b) & 255))
        for v, d in it.product(range(1024), range(12)):
            self.assertEqual(alu.round_even(v, d)[0], round(v / 2**d))

    def test09b(self):
        """逐字节选最近的写，缺地址和缺数据分开；四事件排序"""
        m, addr, stores = memory.MEM, memory.BASE, memory.WRITES
        bytes_, skip = memory.forward(addr, 8, stores, m)
        self.assertEqual(memory.combine(bytes_), 0x17161514ccbb2211)
        self.assertFalse(skip)
        for unknown in (memory.Store("S3", None, 1, 1), memory.Store("S3", addr+3, 1, None)):
            blocked, _ = memory.forward(addr, 8, stores + [unknown], m)
            self.assertIsNone(memory.combine(blocked))
            taken, skip = memory.forward(addr, 8, stores + [unknown], m, True)
            if unknown.addr is None:
                self.assertEqual((taken, skip), (bytes_, {"S3"}))
            else:
                self.assertIsNone(memory.combine(taken))
        for kind, target in (("MP", (1, 0)), ("SB", (0, 0))):
            for (l, r), total, count in zip(it.product((False, True), repeat=2),
                                             (24, 12, 12, 6), (6, 1, 1, 0)):
                orders = memory.orders(kind, l, r)
                self.assertEqual(sum(map(len, orders.values())), total)
                self.assertEqual(len(orders.get(target, ())), count)

    def test10(self):
        """小 ROB 阻止错路提交和旧写回，正确路径保留精确异常"""
        correct, fault = commit.run(0), commit.run(3)
        self.assertEqual(correct.log, ["A3", "B3", "C3", "F", "G"])
        self.assertEqual((correct.trap, correct.stores), (None, [(0x8000, 5)]))
        self.assertEqual(fault.log, ["A3", "B3", "C3", "D3", "E3"])
        self.assertEqual((fault.trap, fault.stores), ((0x1000, 13, 0x5000), []))
        self.assertEqual(fault.registers, {5: 3, 10: 0x5000, 12: 8})


def select(stream, kind, *fields, **filters):
    return [(log.cycle(e), *(e[k] for k in fields))
            for e in stream if e["kind"] == kind and all(e[k] == v for k, v in filters.items())]


class RTL(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with (log.RECORDS / "runs.csv").open() as f:
            cls.runs = {r["case"]: r for r in csv.DictReader(f)}
        cls.records = {case: log.read(case) for case in cls.runs}

    def test11a(self):
        """检查 13 组记录。主程序普通退休口的每一条 PC 都应在下一拍的提交口出现"""
        self.assertEqual(len(self.runs), 13)
        for case, events in self.records.items():
            with self.subTest(case=case):
                meta = self.runs[case]
                self.assertEqual((meta["assertions_armed"], meta["passed"], meta["failed"]),
                                 ("True", "True", "False"))
                retired, rob = log.main_code(events), log.main_code(events, "rob")
                self.assertGreater(len(retired), 0)
                self.assertEqual([(e["time"] + log.PERIOD, e["pc"]) for e in retired],
                                 [(e["time"], e["pc"]) for e in rob])
                if case == "p" or case.startswith("s"):
                    continue
                expected, _, result, faults = decode.run(int(case) if case in ("1", "2") else 0)
                self.assertEqual([(e["pc"], e.get("rd"), e.get("val")) for e in retired], expected)
                actual = select(events, "store", "data", "mask", addr=0x80038000)
                self.assertEqual([s[1:] for s in actual], [] if case == "1" else [(result, 255)])
                trapped = select(events, "trap", "pc", "tval", cause=13)
                self.assertEqual([s[1:] for s in trapped], [(a, b) for a, b, _, _ in faults])

    def test11b(self):
        """从分配到取数、重定向、提交，六次比较和三次训练属于谁"""
        e = self.records["0"]
        self.assertEqual(select(e, "input", "tag", "va")[:7], [
            (-21, 25, 0x4ff4), (-11, 30, 0x4ff8), (-1, 3, 0x4ffc), (0, 8, 0x5000),
            (1, 13, 0x5004), (19, 18, 0x5008), (37, 23, 0x500c)])
        self.assertEqual(select(e, "read", "id", "val"), [
            (106, 0, 7 << 32), (107, 1, 0xfffffffe), (108, 2, 0xfffffffe)])
        self.assertEqual(select(e, "ar", "id", addr=0x80024fc0), [(18, 2)])
        self.assertIn((99, 2), select(e, "r", "id"))
        self.assertEqual(select(e, "compare", "tag", "a", pc=0x1008), [
            (23, 10, 0x5000), (41, 15, 0x5004), (60, 20, 0x5008),
            (108, 27, 7), (109, 0, decode.MASK-1), (111, 5, 0)])
        self.assertIn((113, 0, 28, 0x0fffffff, 0xf9def7ff),
                      select(e, "recover", "head", "n", "live", "done", tag=5, partial=1))
        self.assertIn((112, 4, 16, 13, 2), select(e, "rewind", "row", "wr", "disp", "ret"))
        self.assertEqual([r for r in select(e, "train", "actual", "we") if 0 <= r[0] < 242],
                         [(111, 0, 0), (116, 0, 0), (119, 1, 3)])
        self.assertEqual([r for r in select(e, "edit", "table", "next") if r[0] == 119],
                         [(119, 0, 0x8050), (119, 1, 0x8050)])
        self.assertIn((250, 1), select(e, "cachedone", "ok"))
        self.assertIn((353, 0x80038000), select(e, "grant", "addr"))
        self.assertEqual(select(self.records["1"], "csr", "rd", "val")[:3],
                         [(130, 6, 13), (138, 7, 0x1000), (146, 28, 0x5000)])
        e = self.records["2"]
        self.assertIn((276, sv39.NEW_PTE), select(e, "store", "data", addr=0x80012028))
        self.assertIn((416, 0x80025000), select(e, "output", "addr", tag=10))

    def test11c(self):
        """96 次 NNT 与 96 次循环分支。按保存的历史复核方向表写地址"""
        e = self.records["p"]
        rows = log.pattern(e)
        self.assertEqual(len(log.main_code(e)), 641)
        for pc, directions, misses in ((0x1008, "NNT"*32, [3, 4]), (0x101c, "T"*95+"N", [1, 96])):
            group = [r for r in rows if r["pc"] == pc]
            self.assertEqual("".join("NT"[r["actual"]] for r in group), directions)
            self.assertEqual([i for i, r in enumerate(group, 1) if r["miss"]], misses)
            for r in group:
                for edit in r["edits"]:
                    h = (6, 18, 54, 128)[edit["table"]]
                    self.assertEqual((r["bank"], edit["row"], edit["key"]),
                                     log.key_for(pc, r["hist"], h))
        c = [r for r in rows if r["pc"] == 0x1008]
        self.assertEqual(sum(bool(r["hit"]) for r in c), 61)
        self.assertEqual(sum(r["port"] and r["pred"] for r in c), 31)
        self.assertEqual([r["hist"] for r in c[:6]], [0, 1, 9, 0x27, 0x139, 0x9c9])
        self.assertEqual([log.key_for(0x1008, c[5]["hist"], h) for h in (6, 18)],
                         [(0, 9, 0x019), (0, 461, 0x253)])
        self.assertEqual([(r["old"], r["next"]) for r in c[5]["edits"]], [(0x8330, 0x8335)])

    def test11d(self):
        """非对齐访存，分别核对页、段、字节、完成与普通退休"""
        for i, (va, finish) in enumerate(((0x4ffe, 394), (0x4ffe, 417),
                                               (0x4ff6, 134), (0x4fde, 135))):
            case = f"s{i}"
            with self.subTest(case=case):
                ev = self.records[case]
                base = select(ev, "mastart")[0][0]

                def at(kind, *fields, **filters):
                    return [(t - base, *xs) for t, *xs in select(ev, kind, *fields, **filters)]

                w = int(i == 1)
                begins = [[0, 306], [0, 305], [0], [0]][i]
                self.assertEqual(at("mastart", "va", "store"), [(t, va, w) for t in begins])
                self.assertEqual(at("madone"), [(finish,)])
                fault = [(43 + w, 13 + w * 2, 0x5000)] if i < 2 else []
                self.assertEqual(at("mafault", "cause", "tval"), fault)
                self.assertEqual(at("trap", "cause", "tval", pc=0x1000),
                                 [(t + 2, c, v) for t, c, v in fault])
                self.assertEqual(at("store", "data", "mask", addr=0x80012028),
                                 [(216 + w, 0x2000dcc7, 255)] if i < 2 else [])
                walks = at("mawalk", "vpn")
                self.assertEqual([v for _, v in walks], [4, 5, 4, 5] if i < 2 else [4])
                replies = at("mapte")
                self.assertEqual(len(replies), len(walks))
                self.assertTrue(all(a[0] < b[0] for a, b in zip(walks, replies)))
                requests = at("mareq", "id", "addr", "store", "mask")
                self.assertGreater(requests[0][0], replies[-1][0])
                want = [[(373, 0x80024fe0), (374, 0x80037000)],
                        [(374, 0x80024fe0), (375, 0x80037000)],
                        [(17, 0x80024fe0)], [(18, 0x80024fc0), (19, 0x80024fe0)]][i]
                self.assertEqual(requests, [(t, j, a, w, (0xc0000000, 3)[j] if w else 0)
                                            for j, (t, a) in enumerate(want)])
                ack = [[(389, 0), (393, 1)], [(406, 0), (416, 1)],
                       [(133, 0)], [(132, 1), (134, 0)]][i]
                self.assertEqual(at("maack", "id", "error"), [(t, j, 0) for t, j in ack])
                value = 0xfffffffffffe0000 if i == 2 else 0xffffffff84332211
                self.assertEqual(at("mawb", "rd", "val"), [] if w else [(finish, 5, value)])
                self.assertEqual(at("macount", "own", "ordinary", "count"), [(finish + 1, 1, 0, 1)])
                self.assertEqual(at("marf", "rd", "val"), [] if w else [(finish + 1, 5, value)])
                if i < 2:
                    saved = [(rd, v) for _, rd, v in at("csr", "rd", "val")[:3]]
                    self.assertEqual(saved, [(6, 13 + w * 2), (7, 0x1000), (28, 0x5000)])
                    low, high = 0x2211bbaa, 0xddcc8433
                    self.assertEqual(at("retire", "val", pc=0x9c)[0], (187 + w, low))
                    self.assertEqual(at("retire", "val", pc=0xac)[0], (193 + w, high))
                    if w:
                        low, high = 0x6655bbaa, 0xddcc8877
                    self.assertEqual(at("retire", "val", pc=0x9c)[1][1], low)
                    self.assertEqual(at("retire", "val", pc=0xac)[1][1], high)
                data = at("madata", "id", "data")
                self.assertEqual([a[:2] for a in data], [(374, 0), (375, 1)] if w else [])
                if w:
                    sent = bytes((d >> (8 * b)) & 255 for (_, _, d), (*_, mask) in zip(data, requests)
                                 for b in range(32) if mask & (1 << b))
                    self.assertEqual(sent, bytes.fromhex("55 66 77 88"))
                ordinary = log.main_code(ev)
                self.assertEqual([(log.cycle(x) - base, x["pc"]) for x in ordinary],
                                 [(finish + 6, 0x1004), (finish + 6, 0x1008)])
                self.assertEqual((ordinary[0]["rd"], ordinary[0]["val"]), (9, 1))

    def test11e(self):
        """复核 129 个采样点及四组对照的计时起点"""
        with (log.RECORDS / "sweep.csv").open() as f:
            rows = list(csv.DictReader(f))
        self.assertEqual([int(r["delay"]) for r in rows], list(range(129)))
        for i, r in enumerate(rows):
            self.assertEqual(int(r["span"]), int(r["last"])-int(r["first"])+1)
            self.assertEqual(int(r["compares"]), len(r["order"].split()))
            self.assertEqual(int(r["dropped"]), 22)
            self.assertEqual(int(r["compares"]), 4 + (i >= 14) + (i >= 35))
            if i >= 64:
                self.assertEqual(int(r["span"]), i + 54)
        baseline = log.main_code(self.records["0"])
        for label, delay in (("0", 80), ("d34", 34), ("d35", 35)):
            m = self.runs[label]["marker_cycle"]
            row = sweep.measure(self.records[label], baseline, delay, m)
            self.assertEqual({k: str(v) for k, v in row.items()}, rows[delay])
        for case, a1, c3, last, trap, marker in [
                ("0", 108, 111, 241, 390, 1279), ("hint", 106, 109, 232, 349, 1238),
                ("near", 108, 111, 140, 296, 1185), ("nearhint", 106, 109, 131, 248, 1137)]:
            e = self.records[case]
            retired = log.main_code(e)
            self.assertEqual((log.cycle(retired[0]), log.cycle(retired[-1])), (a1, last))
            self.assertEqual(log.cycle(log.main_code(e, "new")[0]), -23)
            self.assertEqual(select(e, "compare", "a", tag=5, pc=0x1008), [(c3, 0)])
            self.assertEqual(select(e, "trap", "pc"), [(trap, 0x2000)])
            self.assertEqual(int(self.runs[case]["marker_cycle"]), marker)
            self.assertEqual(select(e, "hint", "pc"), [(-12, 0x1008)] if "hint" in case else [])
            self.assertEqual(len(select(e, "output", fault=2)), 0 if "hint" in case else 4)
            self.assertEqual(len(select(e, "ar", addr=0x80012040)), 0 if "near" in case else 1)


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("部分例机使用 assert 检查不变量，请关闭 Python 优化选项。")
    unittest.main(verbosity=2)
