# Copyright 2026 Rattle contributors
# SPDX-License-Identifier: Apache-2.0
"""compare.py PROGRAM: compares what PROGRAM prints with Python's hashlib, and tries inputs and outputs that fail.

It runs PROGRAM, so check it with verify.sh first. It exits with 0 only if every case is as wanted."""
import hashlib, os, random, subprocess, sys

program = os.path.abspath(sys.argv[1])
random.seed(180)
failed = tried = 0


def check(name, good):
    global failed, tried
    tried += 1
    if not good:
        failed += 1
        print('FAILED:', name)


def line(text):
    return (hashlib.sha256(text).hexdigest() + '  -\n').encode()


# All lengths near the ends of blocks and of the program's buffer of 4096 bytes, and some others.
lengths = {*range(0, 200), *range(4030, 4170), *range(8180, 8260), *(random.randrange(300_000) for _ in range(100))}
for length in sorted(lengths):
    text = random.randbytes(length)
    done = subprocess.run([program], input=text, capture_output=True, timeout=60)
    check(f'{length} bytes', (done.returncode, done.stdout) == (0, line(text)))

# The input comes in small pieces, so that reads are short.
for _ in range(20):
    pieces = [random.randbytes(random.randrange(1, 900)) for _ in range(random.randrange(1, 40))]
    process = subprocess.Popen([program], stdin=subprocess.PIPE, stdout=subprocess.PIPE)
    for piece in pieces:
        process.stdin.write(piece)
        process.stdin.flush()
    output = process.communicate(timeout=60)[0]
    check('pieces', (process.returncode, output) == (0, line(b''.join(pieces))))

# A read that fails: a folder, and an input that is closed. It prints nothing and exits with 1.
folder = os.open('/', os.O_RDONLY)
done = subprocess.run([program], stdin=folder, capture_output=True, timeout=60)
check('a folder as input', (done.returncode, done.stdout) == (1, b''))
done = subprocess.run(['/bin/sh', '-c', 'exec "$0" <&-', program], capture_output=True, timeout=60)
check('a closed input', (done.returncode, done.stdout) == (1, b''))

# A write that fails: an output that is closed, and one that can't be written.
done = subprocess.run(['/bin/sh', '-c', 'exec "$0" < /dev/null >&-', program], timeout=60)
check('a closed output', done.returncode == 1)
with open('/dev/null') as reader:
    done = subprocess.run([program], input=b'', stdout=reader, timeout=60)
check('an output for reading only', done.returncode == 1)

print(f'{tried - failed} of {tried} as wanted')
sys.exit(failed != 0)
