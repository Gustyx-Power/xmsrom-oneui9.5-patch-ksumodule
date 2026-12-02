import java.lang.reflect.Field;
import java.lang.reflect.Method;

/** Runs candidate helpers in ART; never requests a valid camera's torch mode. */
public final class FlashlightCompatHarness {
    private static int passed;

    private static void expect(String name, Object expected, Object actual) {
        if (!expected.equals(actual)) {
            throw new AssertionError(name + ": expected " + expected + ", got " + actual);
        }
        passed++;
    }

    public static void main(String[] args) throws Exception {
        if (args.length != 1) {
            throw new IllegalArgumentException("Expected the candidate classes3.dex path");
        }
        ClassLoader loader = new dalvik.system.DexClassLoader(
                args[0], null, null, ClassLoader.getSystemClassLoader());
        android.os.Looper.prepare();
        Class<?> repo = Class.forName(
                "com.android.systemui.samsung.quicksetting.data.repository.SecFlashlightRepositoryImpl",
                true, loader);
        Class<?> camera = Class.forName("android.hardware.camera2.CameraManager");
        Method clamp = repo.getMethod("clampXmsromTorchStrength", int.class, int.class);
        Method maximum = repo.getMethod("getXmsromTorchStrengthMaximum", camera, String.class);
        Method strength = repo.getMethod("setXmsromTorchStrengthSafely", camera, String.class, int.class);
        Method mode = repo.getMethod("setXmsromTorchModeSafely", camera, String.class, boolean.class, int.class);
        Method supported = repo.getMethod("isXmsromTorchStrengthSupported");

        int[] maxima = {Integer.MIN_VALUE, -1, 0, 1, 2, 5, 9, Integer.MAX_VALUE};
        int[] levels = {Integer.MIN_VALUE, -9, 0, 1, 2, 3, 4, 5, 9, Integer.MAX_VALUE};
        for (int max : maxima) {
            for (int level : levels) {
                int expected = max <= 1 ? 0 : Math.min(Math.max(level, 1), max);
                expect("clamp " + level + "/" + max, expected, clamp.invoke(null, level, max));
            }
        }
        for (String id : new String[] {null, "", "0", "xmsrom-missing-torch"}) {
            expect("null manager maximum", 1, maximum.invoke(null, null, id));
        }
        for (int level = 1; level <= 5; level++) {
            expect("null manager strength", false, strength.invoke(null, null, "0", level));
        }
        for (boolean enabled : new boolean[] {false, true}) {
            mode.invoke(null, null, "0", enabled, 3);
            expect("null manager mode", true, true);
        }

        Class<?> unsafeClass = Class.forName("sun.misc.Unsafe");
        Field unsafeField = unsafeClass.getDeclaredField("theUnsafe");
        unsafeField.setAccessible(true);
        Object unsafe = unsafeField.get(null);
        Object repository = unsafeClass.getMethod("allocateInstance", Class.class).invoke(unsafe, repo);
        expect("missing repository manager capability", false, supported.invoke(repository));

        // Read-only camera metadata query using the system context.
        Class<?> activityThread = Class.forName("android.app.ActivityThread");
        Method systemMain = activityThread.getDeclaredMethod("systemMain");
        systemMain.setAccessible(true);
        Object thread = systemMain.invoke(null);
        Method getContext = activityThread.getDeclaredMethod("getSystemContext");
        getContext.setAccessible(true);
        Object context = getContext.invoke(thread);
        Object manager = Class.forName("android.content.Context")
                .getMethod("getSystemService", String.class).invoke(context, "camera");
        int actualMaximum = (Integer) maximum.invoke(null, manager, "0");
        System.out.println("REAL_CAMERA_0_MAXIMUM=" + actualMaximum);
        expect("audited camera0 metadata maximum", 1, actualMaximum);

        Field managerField = repo.getField("cameraManager");
        managerField.setAccessible(true);
        managerField.set(repository, manager);
        repo.getField("torchCameraId").set(repository, "0");
        expect("audited camera0 slider capability", false, supported.invoke(repository));

        // Maximum 1 must return before invoking the unsupported strength API.
        for (int level = 1; level <= 5; level++) {
            expect("audited camera0 unsupported strength " + level, false,
                    strength.invoke(null, manager, "0", level));
        }

        String missing = "xmsrom-missing-torch";
        expect("invalid camera metadata fallback", 1, maximum.invoke(null, manager, missing));
        expect("invalid camera strength rejected", false, strength.invoke(null, manager, missing, 3));
        for (boolean enabled : new boolean[] {false, true}) {
            // This ID does not exist; the real camera-service exception must be contained.
            mode.invoke(null, manager, missing, enabled, 3);
            expect("invalid camera mode exception contained", true, true);
            for (String id : new String[] {null, ""}) {
                mode.invoke(null, manager, id, enabled, 3);
                expect("empty camera mode rejected", true, true);
            }
        }
        System.out.println("VALID_CAMERA_MODE_WRITES=0");
        System.out.println("PASS_TOTAL=" + passed);
        System.exit(0);
    }
}
