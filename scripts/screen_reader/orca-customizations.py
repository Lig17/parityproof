# Loaded only inside the private test session. No speech or sound engine is ever started.
import json
import os
import time

import orca.orca
import orca.settings
import orca.speech as speech

orca.settings.enableSound = False
_out = open(os.path.join(os.environ["OUT"], "spoken.jsonl"), "a", buffering=1)


def _log(text, *_args, **_kw):
    _out.write(json.dumps({"t": time.time(), "text": str(text)}, ensure_ascii=False) + "\n")


speech.init = lambda: None
speech._initSpeechServer = lambda *_: None
speech._speechserver = None
speech._speak = _log
