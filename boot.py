# This file is executed on every boot (including wake-boot from deepsleep)
#import esp
#esp.osdebug(None)
#import webrepl
#webrepl.start()

import gc
import sys

# Fix - ImportError: no module named 'umqtt.robust2'
# https://github.com/fizista/micropython-umqtt.robust2#problems-and-solutions
sys.path.reverse()

gc.collect()

DEBUG = True

print("Boot start")