"""Build a dependency-free Android 7.1+ panel with owner-supplied TLS trust and signing key."""
import argparse
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import zipfile


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--sdk',type=Path,required=True)
    parser.add_argument('--jdk',type=Path,required=True)
    parser.add_argument('--certificate',type=Path,required=True)
    parser.add_argument('--keystore',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    if not os.environ.get('PANEL_SIGNING_PASSWORD'):
        parser.error('Set PANEL_SIGNING_PASSWORD in this process environment')
    source=Path(__file__).resolve().parent/'android'
    output=args.output.resolve();output.mkdir(parents=True,exist_ok=False)
    build=args.sdk/'build-tools/36.0.0';platform=args.sdk/'platforms/android-30/android.jar'
    env=os.environ.copy();env['JAVA_HOME']=str(args.jdk)
    def run(*command):
        result=subprocess.run([str(x) for x in command],capture_output=True,text=True,encoding='utf-8',errors='replace',env=env)
        if result.returncode:
            (output/'build-error.log').write_text(result.stdout+result.stderr)
            raise RuntimeError('Android build failed; inspect the private build log')
        return result.stdout
    if not args.keystore.exists():
        args.keystore.parent.mkdir(parents=True,exist_ok=True)
        run(args.jdk/'bin/keytool.exe','-genkeypair','-keystore',args.keystore,'-alias','panel',
            '-storepass:env','PANEL_SIGNING_PASSWORD','-keypass:env','PANEL_SIGNING_PASSWORD',
            '-keyalg','RSA','-keysize','3072','-validity','3650','-dname','CN=WANCompass Owner Panel')
    assets=output/'assets';shutil.copytree(source/'assets',assets)
    shutil.copyfile(args.certificate,assets/'panel.crt')
    run(build/'aapt2.exe','compile','--dir',source/'res','-o',output/'resources.zip')
    run(build/'aapt2.exe','link','-o',output/'base.apk','--manifest',source/'AndroidManifest.xml',
        '-I',platform,'-A',assets,'-R',output/'resources.zip','--auto-add-overlay')
    classes=output/'classes';classes.mkdir()
    java=list((source/'src').rglob('*.java'))
    run(args.jdk/'bin/javac.exe','--release','8','-classpath',platform,'-d',classes,*java)
    classes_jar=output/'classes.jar'
    with zipfile.ZipFile(classes_jar,'w') as archive:
        for file in classes.rglob('*.class'):archive.write(file,file.relative_to(classes).as_posix())
    dex=output/'dex';dex.mkdir()
    run(build/'d8.bat','--min-api','25','--lib',platform,'--output',dex,classes_jar)
    with zipfile.ZipFile(output/'base.apk','a') as archive:
        for file in dex.glob('*.dex'):archive.write(file,file.name)
    run(build/'zipalign.exe','-p','-f','4',output/'base.apk',output/'aligned.apk')
    apk=output/'WANCompass-Home.apk'
    run(build/'apksigner.bat','sign','--ks',args.keystore,'--ks-key-alias','panel',
        '--ks-pass','env:PANEL_SIGNING_PASSWORD','--key-pass','env:PANEL_SIGNING_PASSWORD',
        '--out',apk,output/'aligned.apk')
    verification=run(build/'apksigner.bat','verify','--verbose','--print-certs',apk)
    (output/'signature-verification.txt').write_text(verification)
    digest=hashlib.sha256(apk.read_bytes()).hexdigest()
    (output/'SHA256.txt').write_text(digest+'  '+apk.name+'\n')
    print('Android release built and signature verified; APK bytes:',apk.stat().st_size)


if __name__=='__main__':main()
