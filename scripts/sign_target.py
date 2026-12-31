#!/usr/bin/env python3
"""توقيع يدوي لهدف التطبيق فقط (App) ببروفايل App Store، وباقي المكتبات بدون تغيير."""
import os, re
PBX = 'ios/App/App.xcodeproj/project.pbxproj'
team = os.environ.get('TEAM_ID', 'Q2L4H7LUPW')
prof = os.environ.get('PROFILE_NAME') or 'Ayed CI AppStore'
s = open(PBX).read()
n = 0
def fix(m):
    global n
    block = m.group(0)
    if 'INFOPLIST_FILE = App/Info.plist;' not in block:
        return block
    for k in ('CODE_SIGN_STYLE', 'CODE_SIGN_IDENTITY', '"CODE_SIGN_IDENTITY[sdk=iphoneos*]"', 'DEVELOPMENT_TEAM', 'PROVISIONING_PROFILE_SPECIFIER', 'PROVISIONING_PROFILE'):
        block = re.sub(r'\n\s*' + re.escape(k) + r' = [^;]*;', '', block)
    add = ('\n\t\t\t\tCODE_SIGN_STYLE = Manual;'
           '\n\t\t\t\tCODE_SIGN_IDENTITY = "Apple Distribution";'
           '\n\t\t\t\tDEVELOPMENT_TEAM = %s;'
           '\n\t\t\t\tPROVISIONING_PROFILE_SPECIFIER = "%s";' % (team, prof))
    block = block.replace('buildSettings = {', 'buildSettings = {' + add, 1)
    n += 1
    return block
s = re.sub(r'buildSettings = \{.*?\n\t\t\t\};', fix, s, flags=re.S)
open(PBX, 'w').write(s)
print('patched App target configs:', n)
assert n >= 1, 'App target not found'
