import sys
import unittest

if len(sys.argv) > 1 and sys.argv[1] == "cli":
    from app import main

    raise SystemExit(main(sys.argv[2:]))

suite = unittest.defaultTestLoader.discover("tests")
result = unittest.TextTestRunner(verbosity=2).run(suite)
raise SystemExit(0 if result.wasSuccessful() else 1)
