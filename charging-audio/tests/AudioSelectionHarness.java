import java.lang.reflect.Method;

/** Run the actual candidate ChargingSound helper in a separate Android process. */
public final class AudioSelectionHarness {
    private static int passed;

    private static void check(Method method, Object context, int original, int expected,
                              String label) throws Exception {
        int actual = (Integer) method.invoke(null, context, original);
        if (actual != expected) throw new AssertionError(label + ": " + actual + " != " + expected);
        passed++;
        System.out.println("PASS " + label + " -> " + actual);
    }

    public static void main(String[] args) throws Exception {
        Class<?> sound = Class.forName("com.android.systemui.power.sound.ChargingSound");
        Class<?> context = Class.forName("android.content.Context");
        Class<?> testContext = Class.forName("XmsromAudioTestContext");
        Method select = sound.getMethod("getXmsromChargingSound", context, int.class);
        for (int original : new int[] {1, 2}) {
            check(select, null, original, original, "null context / original " + original);
            for (int plug : new int[] {0, 1, 2, 3, 4, 8, -1}) {
                Object input = testContext.getConstructor(int.class, int.class).newInstance(0, plug);
                int expected = plug == 1 ? 2 : plug == 2 ? 1 : original;
                check(select, input, original, expected, "plug " + plug + " / original " + original);
            }
            for (int mode = 1; mode <= 4; mode++) {
                Object input = testContext.getConstructor(int.class, int.class).newInstance(mode, 1);
                check(select, input, original, original, "fallback " + mode + " / original " + original);
            }
        }
        System.out.println("PASS_TOTAL=" + passed);
    }
}
