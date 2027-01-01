package cn.alterego.companion;

/** Desktop Java checks of the same policy shipped in the APK. */
public final class PolicyTest {
    private static int checks;

    private static void check(boolean ok) {
        if (!ok) throw new AssertionError("Policy check " + (checks + 1));
        checks++;
    }

    public static void main(String[] args) {
        String base = "http://127.0.0.1:18739";
        check(LocalPolicy.PAIR.equals(base + "/phone/"));
        check(LocalPolicy.isPage(LocalPolicy.PAIR));
        check(!LocalPolicy.isWorkbench(LocalPolicy.PAIR));
        check(LocalPolicy.isWorkbench(base + "/"));
        check(LocalPolicy.isWorkbench(base + "/#body"));
        check(LocalPolicy.belongs(base + "/models/anatomy-male.glb"));
        check(LocalPolicy.belongs(base + "/api/demo/state"));
        check(LocalPolicy.belongs(base));
        check(!LocalPolicy.isPage(base + "/api/demo/state"));
        check(!LocalPolicy.isPage(base + "/models/anatomy-male.glb"));
        for (String s : new String[]{null, "", "file:///tmp/test", "content://docs/page",
                "https://example.org/", "http://localhost:18739/", "http://127.0.0.1:18740/"}) {
            check(!LocalPolicy.belongs(s));
            check(!LocalPolicy.isPage(s));
        }
        check(LocalPolicy.imageOnly(new String[]{"image/jpeg,image/png,.webp"}));
        check(!LocalPolicy.imageOnly(new String[]{"image/jpeg", "application/pdf"}));
        check(!LocalPolicy.imageOnly(new String[]{}));
        check(LocalPolicy.accepted("全身照片.PNG", 1024, true));
        check(LocalPolicy.accepted("报告.PDF", 20L * 1024 * 1024, false));
        check(LocalPolicy.accepted("data.zip", 64L * 1024 * 1024, false));
        check(!LocalPolicy.accepted("data.zip", 64L * 1024 * 1024 + 1, false));
        check(LocalPolicy.accepted("wearable-30d.csv", 300, false));
        check(!LocalPolicy.accepted("data.json", 13L * 1024 * 1024, false));
        check(!LocalPolicy.accepted("report.pdf", 4500, true));
        check(!LocalPolicy.accepted("text", 500, false));
        check(!LocalPolicy.accepted("data.xml", 0, false));
        check(!LocalPolicy.accepted("foo.jpg", -1, true));
        check(!LocalPolicy.accepted(null, 20, false));
        System.out.println("Passed " + checks + " URL, file type and size checks.");
    }
}
