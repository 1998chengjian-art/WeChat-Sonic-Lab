"""Stage only the three known fixtures on iPhone A. No chat operations.

Run without flags for an offline check. --install and --check require the
owner's local lab and USB pairing. These are deliberately separate actions.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import plistlib
import re
import shutil
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / 'cases' / 'fixtures'
SOURCE = ROOT / 'tools' / 'asset_app'
FILES = ('wx-lab.jpg', 'wx-lab.mp4', 'wx-lab.txt')
CHART_COLORS = ((35, 207, 195), (249, 176, 74), (189, 107, 236), (236, 93, 117))
RECEIPT = 'Library/Application Support/wx-lab-prepared.json'


def is_chart(image):
    """Match the four bands on an isolated full-size or center-cropped preview.

    Samples remain inside each panel from 1:1 through 3:2. Pass the image
    rectangle only. This check is not sufficient to distinguish photo/video.
    """
    if image is None or min(image.size) < 32 or not 0.95 <= image.width / image.height <= 1.55:
        return False
    im = image.convert('RGB').resize((100, 100))
    for x, color in zip((10, 34, 65, 89), CHART_COLORS):
        for y in (28, 45, 59):
            if any(abs(a - b) > 40 for a, b in zip(im.getpixel((x, y)), color)):
                return False
    return True


def validate_assets(folder=ASSETS):
    folder = Path(folder)
    hashes = json.loads((folder / 'manifest.json').read_text())
    if not isinstance(hashes, dict) or set(hashes) != set(FILES):
        raise RuntimeError('Expected exactly three lab fixtures')
    for name in FILES:
        path = folder / name
        if not path.is_file() or path.is_symlink() or path.stat().st_size > 1_000_000:
            raise RuntimeError('Missing or unsafe fixture: ' + name)
        if hashlib.sha256(path.read_bytes()).hexdigest() != hashes[name]:
            raise RuntimeError('Fixture changed: ' + name)
    return hashes



def stage_project(directory, folder=ASSETS, stickers=False):
    """Build a throwaway project. No relative links into other user files."""
    source = Path(folder)
    hashes = validate_assets(source)
    work = Path(directory)
    project = work / 'WXLabAssets.xcodeproj'
    project.mkdir(mode=0o700)
    shutil.copyfile(SOURCE / 'project.pbxproj', project / 'project.pbxproj')
    shutil.copyfile(SOURCE / 'Importer.swift', work / 'Importer.swift')
    info = {
        'CFBundleIdentifier': '$(PRODUCT_BUNDLE_IDENTIFIER)',
        'CFBundleDisplayName': 'WX Lab Assets',
        'CFBundleName': '$(PRODUCT_NAME)',
        'CFBundleExecutable': '$(EXECUTABLE_NAME)',
        'CFBundlePackageType': 'APPL',
        'CFBundleVersion': '1',
        'CFBundleShortVersionString': '1.0',
        'LSRequiresIPhoneOS': True,
        'UILaunchScreen': {},
        'UIFileSharingEnabled': True,
        'LSSupportsOpeningDocumentsInPlace': True,
        'NSPhotoLibraryAddUsageDescription': 'Add only the selected Sonic test fixtures to Photos.',
    }
    (work / 'Info.plist').write_bytes(plistlib.dumps(info))
    dest = work / 'fixtures'
    dest.mkdir(mode=0o700)
    for name in FILES:
        shutil.copyfile(source / name, dest / name)
    (dest / 'manifest.json').write_text(json.dumps(hashes))
    if stickers:
        import sticker_fixtures as sf
        names = sf.validate()
        (dest / 'stickers').mkdir(mode=0o700)
        for name in (*names, 'manifest.json'):
            shutil.copyfile(sf.ROOT / name, dest / 'stickers' / name)
        sf.validate(dest / 'stickers')
    if validate_assets(dest) != hashes:
        raise RuntimeError('Staged fixtures do not match')
    return project


def run(cmd, seconds=45):
    # Do not log device IDs, Apple IDs or provisioning material.
    env = dict(os.environ, DEVELOPER_DIR='/Applications/Xcode.app/Contents/Developer')
    for key in list(env):
        if key in ('CPATH', 'LIBRARY_PATH', 'SDKROOT') or key.startswith('DEVICECTL_CHILD_'):
            env.pop(key)
    try:
        return subprocess.check_output(cmd, env=env, stderr=subprocess.DEVNULL, timeout=seconds)
    except (OSError, subprocess.SubprocessError):
        raise RuntimeError('iOS command failed: ' + Path(cmd[0]).name +
                           '. Check Xcode signing, device trust and USB. No action was retried.') from None


def target():
    # Same private binding + developer team as the dedicated WDA. No USB index.
    from wda_session import bound, device, norm, paths
    phone = device('A')
    if norm(phone) != bound('A'):
        raise RuntimeError('A binding changed')
    profile = (paths('A')[4] / 'Build/Products/Debug-iphoneos' /
               'WebDriverAgentRunner-Runner.app/embedded.mobileprovision')
    raw = run(['/usr/bin/security', 'cms', '-D', '-i', profile])
    signed = plistlib.loads(raw)
    teams = signed.get('TeamIdentifier', [])
    if (len(teams) != 1 or not re.fullmatch('[A-Z0-9]{10}', teams[0]) or
            bound('A') not in [norm(item) for item in signed.get('ProvisionedDevices', [])]):
        raise RuntimeError('Use the current lab WDA profile for A')
    team = teams[0]
    return phone, team, 'org.soniclab.wxassets.t' + team.lower()


def validate_built(app, bundle):
    info = plistlib.loads((app / 'Info.plist').read_bytes())
    if (info.get('CFBundleIdentifier') != bundle or
            info.get('UIFileSharingEnabled') is not True or
            info.get('LSSupportsOpeningDocumentsInPlace') is not True or
            not info.get('NSPhotoLibraryAddUsageDescription') or
            validate_assets(app / 'fixtures') != validate_assets()):
        raise RuntimeError('App bundle, iOS permissions or resources do not match')


def install(stickers=False):
    from lab import P, db
    from wda_session import device

    def idle():
        if (db("select count(*) from results where status=0") != '0' or
                db("select count(*) from devices where status in ('TESTING','DEBUGGING','OCCUPY')") != '0'):
            raise RuntimeError('Wait until Sonic is idle')

    idle()
    phone, team, bundle = target()
    with tempfile.TemporaryDirectory(dir=P) as tmp:
        work = Path(tmp)
        project = stage_project(work,stickers=stickers)
        build = work / 'derived'
        print('Building iOS fixture helper for A. Signing may require Xcode.', flush=True)
        run(['/Applications/Xcode.app/Contents/Developer/usr/bin/xcodebuild',
             '-project', project, '-scheme', 'WXLabAssets', '-configuration', 'Debug',
             '-derivedDataPath', build, '-destination', 'id=' + phone,
             '-allowProvisioningUpdates', 'DEVELOPMENT_TEAM=' + team,
             'PRODUCT_BUNDLE_IDENTIFIER=' + bundle, 'COMPILER_INDEX_STORE_ENABLE=NO', 'build'], 240)
        app = build / 'Build/Products/Debug-iphoneos/WXLabAssets.app'
        validate_built(app, bundle)
        if stickers:
            import sticker_fixtures as sf
            sf.validate(app / 'fixtures' / 'stickers')
        idle()
        if device('A') != phone:
            raise RuntimeError('A disconnected or changed')
        cmd = ['/usr/bin/xcrun', 'devicectl', 'device']
        run(cmd + ['install', 'app', '--device', phone, app], 90)
        flag = '--prepare-stickers' if stickers else '--prepare-lab-assets'
        run(cmd + ['process', 'launch', '--device', phone, bundle, '--', flag])
    print('Check WX Lab Assets on A, grant add-only access if desired. '
          'Run --check after setup. Installation alone does not confirm import.')


def verify_receipt(receipt, document, folder=ASSETS):
    expected = validate_assets(folder)
    if json.loads(Path(receipt).read_text()) != expected:
        raise RuntimeError('Fixture receipt does not match the current manifest')
    if hashlib.sha256(Path(document).read_bytes()).hexdigest() != expected[FILES[2]]:
        raise RuntimeError('On-device text fixture differs')
    return expected


def check_device_assets():
    """Read two fixed files in our helper sandbox. No WDA app switching."""
    from lab import P
    phone, _, bundle = target()
    with tempfile.TemporaryDirectory(dir=P) as tmp:
        receipt = Path(tmp) / 'receipt.json'
        document = Path(tmp) / FILES[2]
        for src, dst in [(RECEIPT, receipt), ('Documents/' + FILES[2], document)]:
            run(['/usr/bin/xcrun', 'devicectl', 'device', 'copy', 'from', '--device', phone,
                 '--domain-type', 'appDataContainer', '--domain-identifier', bundle,
                 '--source', src, '--destination', dst], 20)
        return verify_receipt(receipt, document)


def check_stickers():
    from lab import P
    import sticker_fixtures as sf
    phone, _, bundle = target()
    with tempfile.TemporaryDirectory(dir=P) as tmp:
        receipt=Path(tmp)/'stickers.json'
        run(['/usr/bin/xcrun','devicectl','device','copy','from','--device',phone,
             '--domain-type','appDataContainer','--domain-identifier',bundle,
             '--source','Library/Application Support/wx-lab-stickers.json','--destination',receipt],20)
        if json.loads(receipt.read_text()) != sf.validate():
            raise RuntimeError('No matching import receipt for WX-S / WX-G')

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--install', action='store_true', help='Build, install and open the add-only helper on bound A')
    mode.add_argument('--check', action='store_true', help='Read helper receipt and test file on A')
    mode.add_argument('--install-stickers', action='store_true',help='Append only WX-S and WX-G to A, once')
    mode.add_argument('--check-stickers', action='store_true',help='Check the separate two-file receipt')
    args = parser.parse_args()
    validate_assets()
    if args.install_stickers:
        install(stickers=True)
    elif args.check_stickers:
        check_stickers()
        print('WX-S and WX-G import receipt verified. Verify the WeChat sticker panel separately.')
    elif args.install:
        install()
    elif args.check:
        check_device_assets()
        print('A confirmed the Photos import and the matching file. Verify media again in the picker.')
    else:
        print('Three Mac fixture hashes match. No device accessed.')


if __name__ == '__main__':
    try:
        main()
    except (OSError, ValueError, RuntimeError) as error:
        raise SystemExit('Fixture preparation stopped. ' + (str(error) if isinstance(error, RuntimeError)
                                                           else 'Check the local fixtures and receipt.')) from None
