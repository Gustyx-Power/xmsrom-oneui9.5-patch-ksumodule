/** Run the actual patched predicate in an isolated Android app_process VM. */
public final class PolicySmoke {
    public static void main(String[] args) throws Exception {
        java.lang.reflect.Method guard = Class.forName("com.android.server.wm.ActivityStarter")
            .getDeclaredMethod("isXmsromLaunchBlocked", String.class);
        String[] allowed = {null, "", "com.android.settings", "com.android.vending",
            "gr.nikolasspyr.integritycheck.extra", "x.gr.nikolasspyr.integritycheck",
            "GR.NIKOLASSPYR.INTEGRITYCHECK"};
        for (String name : allowed) {
            if (((Boolean) guard.invoke(null, new Object[] {name})).booleanValue()) {
                throw new AssertionError("Unexpected block: " + name);
            }
        }
        if (!((Boolean) guard.invoke(null,
                new Object[] {"gr.nikolasspyr.integritycheck"})).booleanValue()) {
            throw new AssertionError("Exact target was not blocked");
        }
        System.out.println("PASS: exact target blocked; seven null/non-target cases allowed");
    }
}
