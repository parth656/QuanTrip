import os
import sys

# Make travel_tools, travel_graph and app1 importable when pytest is started
# from any directory.
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
