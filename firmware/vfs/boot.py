# This file is executed on every boot (including wake-boot from deepsleep)
#import esp
#esp.osdebug(None)
#import webrepl
#webrepl.start()


# Fix - ImportError: no module named 'umqtt.robust2'
# https://github.com/fizista/micropython-umqtt.robust2#problems-and-solutions
#import sys
#sys.path.reverse()

print("Development mode")