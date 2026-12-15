"""Check test completeness and isolate the two CI artifacts."""

import xml.etree.ElementTree as ET
from pathlib import Path
from zipfile import ZipFile

target = Path("target")
package = "com/aliiensmp/aliienItemBlacklist/"
expected = {path.stem for path in Path("src/test/java").rglob("*Test.java")}
for report in (target / "surefire-reports").glob("TEST-*.xml"):
    suite = ET.parse(report).getroot()
    if not suite.findall("testcase") or any(
        int(suite.attrib[key]) for key in ("errors", "failures", "skipped")
    ):
        raise ValueError(f"Incomplete test suite: {report}")
    expected.discard(suite.attrib["name"].split(".")[-1])
if expected or not (target / "site/jacoco/jacoco.xml").is_file():
    raise ValueError(f"Missing coverage or test suites: {expected}")


def inspect(path, descriptor, required, forbidden):
    with ZipFile(path) as jar:
        lines = jar.read("plugin.yml").decode().splitlines()
        missing = (set(descriptor) - set(lines)) | (set(required) - set(jar.namelist()))
        leaks = [name for name in jar.namelist() if name.startswith(forbidden)]
        if missing or leaks:
            raise ValueError(f"{path}: missing {missing}, unexpected {leaks}")


version = ET.parse("pom.xml").findtext("{*}version")
plugin = target / f"AliienItemBlacklist-{version}.jar"
common = ["api-version: '1.21.1'", "folia-supported: true"]
test_code = (
    "org/junit/",
    "org/mockito/",
    "be/seeseemelk/mockbukkit/",
    "org/mockbukkit/",
)
fixtures = tuple(
    str(p.relative_to("target/test-classes"))
    for p in (target / "test-classes").rglob("*.class")
)
inspect(
    plugin,
    common
    + [
        "name: AliienItemBlacklist",
        f"version: '{version}'",
        "main: com.aliiensmp.aliienItemBlacklist.AliienItemBlacklist",
    ],
    ["config.yml", "messages.yml", "settings.yml"]
    + [
        package + entry
        for entry in (
            "AliienItemBlacklist.class",
            "listeners/ItemBlacklistListener.class",
            "core/AliienCore.class",
            "core/lib/boostedyaml/YamlDocument.class",
            "acf/commands/PaperCommandManager.class",
            "bstats/bukkit/Metrics.class",
        )
    ],
    test_code + fixtures + ("probe/",),
)
inspect(
    target / "BlacklistProbe.jar",
    common
    + [
        "name: AliienItemBlacklistCompatibility",
        "main: probe.BlacklistProbe",
        "depend: [AliienItemBlacklist]",
    ],
    ["probe/BlacklistProbe.class"],
    test_code + ("com/aliiensmp/",),
)
(target / "release").mkdir(exist_ok=True)
(target / "release/AliienItemBlacklist.jar").write_bytes(plugin.read_bytes())
