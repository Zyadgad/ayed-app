#!/usr/bin/env python3
"""يجهز مشروع iOS بعد cap add: الأذونات، الإشعارات، اسم التطبيق، الاتجاه، والآيفون فقط."""
import plistlib, re, sys, os
root = 'ios/App/App'
pl_path = f'{root}/Info.plist'
with open(pl_path, 'rb') as f:
    pl = plistlib.load(f)
pl['CFBundleDisplayName'] = 'عائد'
pl['CFBundleDevelopmentRegion'] = 'ar'
pl['CFBundleLocalizations'] = ['ar', 'en']
pl['NSCameraUsageDescription'] = 'نستخدم الكاميرا لمسح كود بطاقة العميل وإضافة الختم بسرعة.'
pl['NSLocationWhenInUseUsageDescription'] = 'نستخدم موقعك مرة واحدة لتحديد موقع محلك، عشان تطلع بطاقة العميل على جواله لما يقرب منك.'
pl['NSPhotoLibraryAddUsageDescription'] = 'لحفظ بوستر كود QR الخاص بمحلك في الصور.'
pl['ITSAppUsesNonExemptEncryption'] = False
pl['UIBackgroundModes'] = ['remote-notification']
pl['UISupportedInterfaceOrientations'] = ['UIInterfaceOrientationPortrait']
pl.pop('UISupportedInterfaceOrientations~ipad', None)
pl['UIRequiresFullScreen'] = True
with open(pl_path, 'wb') as f:
    plistlib.dump(pl, f)

# Entitlements للإشعارات
ent = f'{root}/App.entitlements'
with open(ent, 'wb') as f:
    plistlib.dump({'aps-environment': 'production'}, f)

# ربط ملف الـ entitlements + آيفون فقط في إعدادات المشروع
pbx_path = 'ios/App/App.xcodeproj/project.pbxproj'
pbx = open(pbx_path).read()
if 'CODE_SIGN_ENTITLEMENTS' not in pbx:
    pbx = re.sub(r'(INFOPLIST_FILE = App/Info\.plist;)', r'\1\n\t\t\t\tCODE_SIGN_ENTITLEMENTS = App/App.entitlements;', pbx)
pbx = re.sub(r'TARGETED_DEVICE_FAMILY = "1,2";', 'TARGETED_DEVICE_FAMILY = 1;', pbx)
open(pbx_path, 'w').write(pbx)

# AppDelegate: تمرير توكن الإشعارات لـ Capacitor
ad_path = f'{root}/AppDelegate.swift'
ad = open(ad_path).read()
if 'didRegisterForRemoteNotificationsWithDeviceToken' not in ad:
    hook = '''
    func application(_ application: UIApplication, didRegisterForRemoteNotificationsWithDeviceToken deviceToken: Data) {
        NotificationCenter.default.post(name: .capacitorDidRegisterForRemoteNotifications, object: deviceToken)
    }

    func application(_ application: UIApplication, didFailToRegisterForRemoteNotificationsWithError error: Error) {
        NotificationCenter.default.post(name: .capacitorDidFailToRegisterForRemoteNotifications, object: error)
    }
'''
    idx = ad.rfind('}')
    ad = ad[:idx] + hook + ad[idx:]
    open(ad_path, 'w').write(ad)
print('patched iOS project')
