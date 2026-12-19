"""Entry point.   python main.py          -> GUI demo
                  python main.py --cli    -> command-line menu"""
import sys
if "--cli" in sys.argv:
    from parking.cli import main
else:
    from parking.gui import main
main()
