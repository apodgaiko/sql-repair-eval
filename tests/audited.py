"""Run in a fresh interpreter. No real key is accessed or needed."""
import sys
import unittest
import warnings

violations = []


def audit(event, args):
    banned = event.startswith("socket.") or event in (
        "os.system", "os.spawn", "os.exec", "os.fork", "os.forkpty", "os.posix_spawn",
        "pty.spawn", "os.startfile")
    if event == "subprocess.Popen":
        executable, argv, cwd, env = args
        banned = (executable != "/usr/bin/sandbox-exec" or argv[:2] != [executable, "-f"]
                  or argv[4:8] != ["-ISB", "-X", "utf8", "-c"]
                  or env != {"PATH": "/usr/bin", "TMPDIR": str(cwd)})
    if event == "open" or event.startswith("os."):
        banned |= any("openai_api_key" in str(a) or "when-done-means-done" in str(a)
                      for a in args[:2] if isinstance(a, (str, bytes)))
    if banned:
        violations.append(event)
        raise AssertionError(event)


sys.addaudithook(audit)
with warnings.catch_warnings(record=True) as seen:
    warnings.simplefilter("always")
    result = unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.discover("tests", top_level_dir="."))
    import gc
    gc.collect()
    print("warnings", len(seen), "unexpected rejections", violations)
    if seen:
        print([str(w.message) for w in seen])
    sys.exit(int(not result.wasSuccessful() or bool(violations or seen)))
