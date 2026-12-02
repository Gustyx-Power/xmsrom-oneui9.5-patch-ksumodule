import java.lang.reflect.Method;

/** Exercise the candidate's pure icon selector without changing battery state. */
public final class NowBarIconHarness {
    private static int passed;

    public static void main(String[] args) throws Exception {
        Class<?> utils = Class.forName("com.android.systemui.power.utils.ChargerAnimationUtils");
        Method original = utils.getMethod("getNowBarChargingIconId", int.class);
        Method select = utils.getMethod("getXmsromNowBarChargingIconId", int.class, int.class);
        int[] types = {-1, 0, 1, 2, 3, 4, 5, 6, 0x208};
        // Repeated sources cover AC -> USB -> other -> AC without retained state.
        int[] plugs = {0, 1, 2, 4, 8, -1, 3, 1, 2, 0, 1};
        for (int type : types) {
            int fallback = (Integer) original.invoke(null, type);
            for (int plug : plugs) {
                int expected = plug == 1 ? 0x7e081095 : plug == 2 ? 0x7e081094 : fallback;
                int actual = (Integer) select.invoke(null, type, plug);
                if (actual != expected) {
                    throw new AssertionError("type=" + type + " plug=" + plug
                            + " actual=" + actual + " expected=" + expected);
                }
                passed++;
            }
        }
        System.out.println("PASS_TOTAL=" + passed);
    }
}
