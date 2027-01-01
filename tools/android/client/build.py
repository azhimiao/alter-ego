"""Build an Android USB companion on Windows. No device access and no Gradle.

Only SDK build tools, JDK 21 and Python 3.11+ are needed. Each invocation
creates a new development signing key in a separate private work folder.
"""
from __future__ import annotations

import argparse
import hashlib
import os
from pathlib import Path
import re
import secrets
import shutil
import subprocess
import tempfile
from zipfile import ZipFile
from xml.etree import ElementTree

SRC = Path(__file__).resolve().parent
MIN_API = 28
TARGET_API = 36
APP = "cn.alterego.companion"


def execute(*command, cwd=None, capture=False, password=None):
    env = os.environ.copy()
    if password:
        env["ALTER_EGO_BUILD_PASS"] = password
    result = subprocess.run(
        [str(it) for it in command], cwd=cwd, env=env, check=True, shell=False,
        stdout=subprocess.PIPE if capture else None,
    )
    if capture:
        return result.stdout.decode("utf-8", errors="replace").replace("\r\n", "\n")
    return ""


def digest(path):
    with path.open("rb") as data:
        return hashlib.file_digest(data, "sha256").hexdigest()


def build(sdk: Path, jdk: Path, work: Path, out: Path, version: str):
    android = sdk / "platforms" / f"android-{TARGET_API}" / "android.jar"
    tools = sdk / "build-tools" / version
    java = jdk / "bin/java.exe"
    javac = jdk / "bin/javac.exe"
    jar = jdk / "bin/jar.exe"
    keytool = jdk / "bin/keytool.exe"
    aapt = tools / "aapt2.exe"
    align = tools / "zipalign.exe"
    d8 = tools / "lib/d8.jar"
    signer = tools / "lib/apksigner.jar"
    for dep in (android, java, javac, jar, keytool, aapt, align, d8, signer):
        if not dep.is_file():
            raise FileNotFoundError(dep)
    if out.exists() or out.suffix.lower() != ".apk":
        raise ValueError("Choose a new .apk filename outside the application folder.")
    if any(p.is_relative_to(SRC.parents[2]) for p in (out, work)):
        raise ValueError("Keep APK and build keys outside the Windows application.")
    work.mkdir(parents=True, exist_ok=True)
    stage = Path(tempfile.mkdtemp(prefix="build-", dir=work)).resolve()
    print("Build folder", stage, flush=True)
    resources = stage / "compiled.zip"
    unsigned = stage / "unsigned.apk"
    aligned = stage / "aligned.apk"
    signed = stage / "checked.apk"
    key = stage / "local-testing.p12"
    for name in ("src", "classes", "tests", "dex"):
        (stage / name).mkdir()
    execute(aapt, "compile", "--dir", SRC / "res", "-o", resources)
    execute(aapt, "link", "-I", android, "--manifest", SRC / "AndroidManifest.xml",
            "--java", stage / "src", "--min-sdk-version", MIN_API, "--target-sdk-version",
            TARGET_API, "--no-auto-version", "-o", unsigned, resources)
    code = sorted((SRC / "src").rglob("*.java")) + sorted((stage / "src").rglob("*.java"))
    execute(javac, "--release", "11", "-encoding", "UTF-8", "-g:none", "-classpath", android,
            "-d", stage / "classes", *code)
    execute(javac, "--release", "11", "-encoding", "UTF-8", "-classpath", stage / "classes",
            "-d", stage / "tests", SRC / "tests/PolicyTest.java")
    execute(java, "-cp", os.pathsep.join(str(stage / n) for n in ("classes", "tests")),
            APP + ".PolicyTest")
    execute(jar, "--create", "--file", stage / "app.jar", "-C", stage / "classes", ".")
    execute(java, "-cp", d8, "com.android.tools.r8.D8", "--release", "--min-api", MIN_API,
            "--output", stage / "dex", "--lib", android, stage / "app.jar")
    with ZipFile(unsigned, "a") as apk:
        apk.write(stage / "dex/classes.dex", arcname="classes.dex")
    execute(align, "-p", "4", unsigned, aligned)

    # The key belongs only to this development build. No password appears in
    # program arguments or output. Nothing reads the developer's default keystore.
    password = secrets.token_urlsafe(32)
    execute(keytool, "-genkeypair", "-keystore", key, "-alias", "localcompanion",
            "-storetype", "PKCS12", "-storepass:env", "ALTER_EGO_BUILD_PASS",
            "-keypass:env", "ALTER_EGO_BUILD_PASS", "-keyalg", "RSA", "-keysize", "3072",
            "-sigalg", "SHA256withRSA", "-validity", "3650",
            "-dname", "CN=ALTER EGO USB Companion Local Build, OU=Research", password=password)
    execute(java, "-jar", signer, "sign", "--ks", key, "--ks-key-alias", "localcompanion",
            "--ks-pass", "env:ALTER_EGO_BUILD_PASS", "--key-pass", "env:ALTER_EGO_BUILD_PASS",
            "--v1-signing-enabled", "false", "--v2-signing-enabled", "true",
            "--v3-signing-enabled", "true", "--v4-signing-enabled", "false",
            "--out", signed, aligned, password=password)
    execute(java, "-jar", signer, "verify", "--verbose", "--print-certs", signed)
    execute(align, "-c", "-p", "4", signed)
    info = execute(aapt, "dump", "badging", signed, capture=True)
    (stage / "app-info.txt").write_text(info, encoding="utf-8")
    if f"package: name='{APP}'" not in info or not re.search(
            rf"^(?:minSdkVersion|sdkVersion):'{MIN_API}'", info, re.MULTILINE):
        raise ValueError("Invalid package identity or minimum SDK")
    if f"launchable-activity: name='{APP}.CompanionActivity'" not in info:
        raise ValueError("Missing launcher activity")
    if f"targetSdkVersion:'{TARGET_API}'" not in info or "application-debuggable" in info:
        raise ValueError("Invalid target SDK or debuggable package")
    permissions = set(re.findall(r"uses-permission: name='([^']+)'", info))
    if permissions != {"android.permission.RECORD_AUDIO", "android.permission.INTERNET"}:
        raise ValueError("Unexpected application permissions: " + repr(permissions))
    print("Permissions:", sorted(permissions))
    config = ElementTree.parse(SRC / "res/xml/loopback.xml").getroot()
    if [d.text for d in config.iter("domain")] != ["127.0.0.1"]:
        raise ValueError("Unexpected network configuration")
    with ZipFile(signed) as archive:
        if archive.testzip() is not None:
            raise ValueError("Invalid APK contents")
        for name in archive.namelist():
            if name not in ("AndroidManifest.xml", "classes.dex", "resources.arsc") and not name.startswith("res/"):
                raise ValueError("Unexpected packaged file: " + name)
    out.parent.mkdir(parents=True, exist_ok=True)
    with signed.open("rb") as data, out.open("xb") as file:
        shutil.copyfileobj(data, file)
    if digest(out) != digest(signed):
        raise ValueError("APK did not match verified copy")
    print("APK:", out, out.stat().st_size, "bytes")
    print("SHA-256:", digest(out))


def default_jdk():
    if home := os.environ.get("JAVA_HOME"):
        return home
    path = shutil.which("javac")
    return str(Path(path).resolve().parent.parent) if path else ""


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--sdk", type=Path, default=os.environ.get("ANDROID_HOME") or
                    str(Path(os.environ.get("LOCALAPPDATA", "")) / "Android/Sdk"))
    ap.add_argument("--jdk", type=Path, default=default_jdk())
    ap.add_argument("--tools", default="35.0.0")
    ap.add_argument("--work", type=Path, required=True)
    ap.add_argument("--output", type=Path, required=True)
    args = ap.parse_args()
    build(args.sdk.resolve(), args.jdk.resolve(), args.work.resolve(),
          args.output.resolve(), args.tools)
