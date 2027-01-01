"""The command line."""

import argparse
import logging
import sys
import time

from . import check, detectors, models, settings
from .fetch import fetch
from .label import label
from .notify import notify
from .prune import prune
from .status import status
from .store import Store, Unsafe

log = logging.getLogger("cat_scan")


def _label(store, values, minutes=None):
    deadline = None if minutes is None else time.time() + minutes * 60
    return label(store, values, lambda: detectors.load(values), deadline)


STAGES = {
    "fetch": lambda store, values: fetch(store, values, time.time()),
    "label": _label,
    "prune": lambda store, values: prune(store, values, time.time()),
    "notify": lambda store, values: notify(store, values, time.time()),
}


def _stage(store, values, name, action):
    """Runs one stage unless another process is at it. Returns whether nothing went wrong."""
    with store.lock(name) as free:
        if not free:
            log.info("%s: another run is at it", name)
            return True
        try:
            done = action(store, values)
        except Exception as error:
            log.error("%s failed: %s", name, error)
            log.debug("", exc_info=True)
            return False
    log.info("%s: %d", name, done)
    return True


def run(store, values):
    """All stages, for a timer. Labelling stops after a while, so that fetching goes on."""
    stages = STAGES
    if values.label_minutes:
        stages = STAGES | {"label": lambda s, v: _label(s, v, v.label_minutes)}
    # A list, so that every stage runs, whatever became of those before.
    ok = [_stage(store, values, name, action) for name, action in stages.items()]
    return 0 if all(ok) else 1


def _status(store, values):
    counts = status(store, values, time.time())
    for key in ("pictures", "unlabelled", "unreadable", "sure", "doubtful", "waiting", "answered"):
        print(f"{key:<12}{counts[key]}")
    print(f"{'not sure':<12}{counts['unsure']}")
    print("Wrong although sure, in a random sample of visits:")
    for kind, text in (("sure_cat", "a cat"), ("sure_empty", "no cat")):
        checked, wrong = counts[f"{kind}_checked"], counts[f"{kind}_wrong"]
        result = f"{wrong} of {checked} ({wrong / checked:.0%})" if checked else "none checked"
        print(f"  {text + ':':<10}{result}, not sure on {counts[f'{kind}_unsure']}")
    return 0


def _check(store, values):
    server = check.make_server(store, values)
    print(f"Open http://127.0.0.1:{server.server_address[1]}/ on this computer.", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


def _models(store, values):
    for name in values.detectors:
        print(models.download(models.MODELS[name], values.models_directory), flush=True)
    return 0


def main(arguments=None):
    parser = argparse.ArgumentParser(prog="cat-scan", description=__doc__)
    parser.add_argument("--config", help="the settings file")
    commands = {
        "fetch": "copy new pictures from the source",
        "label": "look for cats in the new pictures",
        "check": "open the page for checking",
        "prune": "delete old pictures that got no answer",
        "notify": "tell that pictures wait",
        "run": "fetch, label, prune and notify",
        "status": "say what there is",
        "models": "download the model files",
    }
    subparsers = parser.add_subparsers(dest="command", required=True)
    for name, text in commands.items():
        subparsers.add_parser(name, help=text, description=text)
    options = parser.parse_args(arguments)
    logging.basicConfig(format="%(message)s", level=logging.INFO, stream=sys.stderr, force=True)

    try:
        values = settings.load(options.config)
        store = Store(values.data)
    except (settings.Wrong, Unsafe, OSError) as error:
        log.error("%s", error)
        return 2
    if options.command in STAGES:
        return 0 if _stage(store, values, options.command, STAGES[options.command]) else 1
    actions = {"run": run, "status": _status, "check": _check, "models": _models}
    try:
        return actions[options.command](store, values)
    except Exception as error:
        log.error("%s failed: %s", options.command, error)
        return 1
