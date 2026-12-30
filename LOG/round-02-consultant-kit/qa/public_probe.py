"""Dev-only bridge for authorized public drawings. Never copy to an official entry.

Keep reconstruction records small. No prompts, images, credentials or model
reasoning are written to the log. The consumer needs the original public PNGs.
"""

import base64
import hashlib
import sys
import zlib

import taskbridge
from reader import js, sha
from serve import solve

MARK = "PLE_PROOF_V2"
LIMIT = 2600000  # leave room for other lines under the kit's 4 MiB log limit


class Recorder:
    def __init__(self, write):
        self.write = write
        self.count = 0
        self.used = 0
        self.chain = hashlib.sha256()

    def emit(self, event):
        compressed = zlib.compress(js(event).encode(), 9)
        identifier = sha(compressed)
        payload = base64.b64encode(compressed).decode("ascii")
        if self.used + len(payload) > LIMIT:
            raise ValueError("Proof journal limit. Use the local public sheet reader.")
        self.used += len(payload)
        self.chain.update(compressed)
        self.count += 1
        for part in range(0, len(payload), 3400):
            self.write(
                f"{MARK} {self.count} {identifier} {part} {len(payload)} "
                + payload[part : part + 3400]
            )

    async def capture(self, im, recipe, result):
        self.emit({"recipe": recipe, "result": result})

    def finish(self):
        self.write(f"{MARK}_END {self.count} {self.chain.hexdigest()}")


async def public_session(session):
    def log(s):
        print(s, file=sys.stderr, flush=True)

    recorder = Recorder(log)
    try:
        return await solve(
            session, capture=recorder.capture, trace=lambda v: log("ROLE_V2 " + js(v))
        )
    finally:
        recorder.finish()


if __name__ == "__main__":
    taskbridge.run(public_session)
