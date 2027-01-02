# Let paracon.py import its sibling modules, as it does when it is run.

import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).parent.parent / 'paracon'))
