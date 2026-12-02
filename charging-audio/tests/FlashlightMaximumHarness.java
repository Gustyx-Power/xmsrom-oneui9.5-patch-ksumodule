import android.hardware.camera2.CameraAccessException;
import dalvik.system.DexClassLoader;
import java.lang.reflect.InvocationTargetException;
import java.lang.reflect.Method;

/** Runs the extracted maximum helper in ART using metadata fixtures only. */
public final class FlashlightMaximumHarness {
    private static final String CAMERA_ID = "fixture-camera";
    private static int passed;

    public static final class Characteristics {
        public static final class Key {}

        public static final Key FLASH_INFO_STRENGTH_MAXIMUM_LEVEL = new Key();
        private final Object value;
        private RuntimeException failure;
        private int reads;

        Characteristics(Object value) {
            this.value = value;
        }

        public Object get(Key key) {
            if (key != FLASH_INFO_STRENGTH_MAXIMUM_LEVEL) {
                throw new AssertionError("Unexpected characteristics key");
            }
            reads++;
            if (failure != null) {
                throw failure;
            }
            return value;
        }
    }

    public static final class Manager {
        private final Characteristics characteristics;
        private RuntimeException queryFailure;
        private CameraAccessException accessFailure;
        private int queries;

        Manager(Characteristics characteristics) {
            this.characteristics = characteristics;
        }

        public Characteristics getCameraCharacteristics(String cameraId)
                throws CameraAccessException {
            queries++;
            if (!CAMERA_ID.equals(cameraId)) {
                throw new AssertionError("Unexpected fixture camera ID: " + cameraId);
            }
            if (queryFailure != null) {
                throw queryFailure;
            }
            if (accessFailure != null) {
                throw accessFailure;
            }
            return characteristics;
        }
    }

    private static Manager manager(Object value) {
        return new Manager(new Characteristics(value));
    }

    private static void expect(Method maximum, String name, int expected, Manager manager,
            String cameraId, int expectedQueries, int expectedReads) throws Exception {
        Object actual;
        try {
            actual = maximum.invoke(null, manager, cameraId);
        } catch (InvocationTargetException failure) {
            throw new AssertionError(name + ": helper threw", failure.getCause());
        }
        if (!Integer.valueOf(expected).equals(actual)) {
            throw new AssertionError(name + ": expected " + expected + ", got " + actual);
        }
        int queries = manager == null ? 0 : manager.queries;
        int reads = manager == null || manager.characteristics == null
                ? 0 : manager.characteristics.reads;
        if (queries != expectedQueries || reads != expectedReads) {
            throw new AssertionError(name + ": expected queries/reads " + expectedQueries
                    + "/" + expectedReads + ", got " + queries + "/" + reads);
        }
        passed++;
        System.out.println("PASS " + name + "=" + actual);
    }

    public static void main(String[] args) throws Exception {
        if (args.length != 1) {
            throw new IllegalArgumentException("Expected the standalone maximum.dex path");
        }
        ClassLoader loader = new DexClassLoader(args[0], null, null,
                FlashlightMaximumHarness.class.getClassLoader());
        Method maximum = Class.forName("TestMaximum", true, loader).getMethod(
                "getXmsromTorchStrengthMaximum", Manager.class, String.class);

        // First case makes the historical if-gt mutation fail on a positive maximum.
        int[][] maxima = {
            {2, 2}, {Integer.MIN_VALUE, 1}, {-1, 1}, {0, 1}, {1, 1},
            {5, 5}, {9, 9}, {Integer.MAX_VALUE, Integer.MAX_VALUE}
        };
        for (int[] test : maxima) {
            expect(maximum, "maximum " + test[0], test[1], manager(test[0]), CAMERA_ID, 1, 1);
        }
        expect(maximum, "null metadata", 1, manager(null), CAMERA_ID, 1, 1);
        expect(maximum, "string metadata", 1, manager("2"), CAMERA_ID, 1, 1);
        expect(maximum, "long metadata", 1, manager(Long.valueOf(2)), CAMERA_ID, 1, 1);
        expect(maximum, "object metadata", 1, manager(new Object()), CAMERA_ID, 1, 1);
        expect(maximum, "null manager", 1, null, CAMERA_ID, 0, 0);
        expect(maximum, "null manager and ID", 1, null, null, 0, 0);
        expect(maximum, "null manager and empty ID", 1, null, "", 0, 0);
        expect(maximum, "null ID", 1, manager(5), null, 0, 0);
        expect(maximum, "empty ID", 1, manager(5), "", 0, 0);

        Manager queryFailure = manager(5);
        queryFailure.queryFailure = new IllegalStateException("fixture query failure");
        expect(maximum, "query RuntimeException", 1, queryFailure, CAMERA_ID, 1, 0);

        Manager accessFailure = manager(5);
        accessFailure.accessFailure = new CameraAccessException(
                CameraAccessException.CAMERA_ERROR, "fixture camera access failure");
        expect(maximum, "query CameraAccessException", 1, accessFailure, CAMERA_ID, 1, 0);

        Manager readFailure = manager(5);
        readFailure.characteristics.failure = new IllegalArgumentException("fixture read failure");
        expect(maximum, "read RuntimeException", 1, readFailure, CAMERA_ID, 1, 1);
        expect(maximum, "null characteristics", 1, new Manager(null), CAMERA_ID, 1, 0);

        System.out.println("REAL_CAMERA_QUERIES=0");
        System.out.println("TORCH_WRITES=0");
        System.out.println("PASS_TOTAL=" + passed);
    }
}
