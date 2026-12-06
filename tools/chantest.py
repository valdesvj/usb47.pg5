#!/usr/bin/env python3
"""chantest.py - every channel of the DMCP5 3.58 serial console, both ways, from a program's side, with SERTEST.pg5
1.1 (make sertest): can a program read channels 0 and 1 (and 4..10), and write on 0 and 1, with DMCP's streams
(LCD rows, key reports, printf) off and on? Where does printf go while SERIO_SEND_PRINTF is off?

  python3 tools/chantest.py /dev/ttyACM0      (about 30 s, nothing to press; QUIT at the end puts the settings back)

Writes chantest_<date>.log and chantest_<date>_wire.txt. The lines sent on channels 0 and 1 start with ZZ, so DMCP's
channel 0 commands (V, KP, KR, K, L, B) cannot match them.
"""
import datetime
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sertest import Port                               # noqa: E402

LCD, KEYS, PRINTF = 0x11, 0x12, 0x10                   # SERIO_SEND_LCD, SERIO_SEND_KEYS, SERIO_SEND_PRINTF


class Chan:
    def __init__(self, port, log):
        self.p, self.logf = port, log

    def log(self, s=''):
        print(s)
        self.logf.write(s + '\n')
        self.logf.flush()

    def cmd(self, text, expect, timeout=3.0):
        since = self.p.mark()
        self.p.send(2, text)
        ln = self.p.reply(2, expect, timeout, since)
        return ln.text if ln else None

    def io(self, op, val='R'):
        r = self.cmd('IO %d %s' % (op, val), 'IO')
        return r

    def peek(self, ch):
        return self.cmd('INPEEK %d' % ch, 'INPEEK')

    def drain(self, ch):
        for _ in range(20):
            r = self.peek(ch)
            if r is None or ' n=0 ' in r or ' n=-' in r:
                return r
        return r

    def others(self, since, ch):
        return ['ch%d %r' % (l.ch, l.text[:40]) for l in self.p.lines[since:] if l.ch == ch]

    def round(self, on):
        v = 1 if on else 0
        self.log('== streams %s: SERIO_SEND_LCD, SERIO_SEND_KEYS, SERIO_SEND_PRINTF = %d' % ('on' if on else 'off', v))
        for op in (LCD, KEYS, PRINTF):
            self.log('  set 0x%02x %d: %s' % (op, v, self.io(op, v)))
        for ch in (0, 1):
            self.log('  before, ch%d: %s' % (ch, self.drain(ch)))
        for ch in (0, 1, 4, 5, 10):
            since = self.p.mark()
            self.p.send(ch, 'ZZCH%d hello' % ch)
            self.p.collect(0.5)
            self.log('  IN  ch%-2d a line ZZCH%d: %s' % (ch, ch, self.peek(ch)))
            self.log('             again: %s' % self.peek(ch))
            back = [x for x in self.others(since, ch) if 'ZZCH' in x]
            if back:
                self.log('             came back on the wire: %s' % back)
        since = self.p.mark()
        for i in range(3):
            self.p.send(1, 'ZZCH1 line %d' % i)
        self.p.collect(0.5)
        self.log('  IN  ch1  three lines: ' + ' | '.join(self.peek(1) or 'no answer' for _ in range(4)))
        since = self.p.mark()
        self.p.send(0, 'V')
        v = self.p.reply(0, 'V|', 2.0, since)
        self.log('  IN  ch0  V: DMCP answer %s; program: %s' % ('V|...' if v else 'none', self.peek(0)))
        for ch in (0, 1):
            since = self.p.mark()
            r = self.cmd('CHAN %d T%d out' % (ch, ch), 'CHAN %d sent' % ch)
            ln = self.p.wait(lambda l, ch=ch: l.text == 'T%d out' % ch, 0.8, since)
            self.log('  OUT ch%d  program line: %s (%s)' % (ch, 'arrived on ch%d' % ln.ch if ln else 'not seen', r))
        for c, mark in (('PRINTF', 'PRINTF hello 42'), ('PRINTFOFF', 'PRINTF off 43')):
            since = self.p.mark()
            r = self.cmd(c, c)
            ln = self.p.wait(lambda l, m=mark: m in l.text, 0.8, since)
            self.log('  OUT %-9s printf: %s (%s)' % (c, 'arrived on ch%d' % ln.ch if ln else 'not seen', r))
        self.log()


def main():
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    stamp = datetime.datetime.now().strftime('%Y%m%d_%H%M')
    with open('chantest_%s_wire.txt' % stamp, 'w') as wire, open('chantest_%s.log' % stamp, 'w') as log:
        p = Port(sys.argv[1], wire)
        p.open()
        t = Chan(p, log)
        try:
            r = t.cmd('PING chantest', 'PONG', 5.0)
            if r is None:
                raise SystemExit('no PONG on channel 2: is SERTEST 1.1 running?')
            since = p.mark()
            p.send(0, 'V')
            v = p.reply(0, 'V|', 2.0, since)
            t.log('chantest %s  %s' % (stamp, v.text if v else 'no V answer'))
            if not v or 'VER 1.1' not in v.text:
                t.log('WARNING: not SERTEST 1.1: INPEEK and PRINTFOFF are missing in older builds')
            start = {op: t.io(op) for op in (LCD, KEYS, PRINTF)}
            t.log('switches at start: %s' % start)
            t.log()
            t.round(False)
            t.round(True)
        finally:
            r = t.cmd('QUIT', 'QUIT', 5.0)
            t.log('QUIT: %s' % r)
            p.close()
    print('log: chantest_%s.log' % stamp)


if __name__ == '__main__':
    main()
