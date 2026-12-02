import java.lang.reflect.Field;
import java.lang.reflect.Method;

/** Exercises the final services.jar helper in a separate Android ART process. */
public final class ChargeBridgeHarness {
    private static Class<?> health;
    private static Method classify;
    private static int passed;

    private static void set(Object object, String name, Object value) throws Exception {
        Field field = health.getField(name);
        field.set(object, value);
    }

    private static void check(String name, boolean ac, boolean usb, boolean wireless,
                              int current, int voltage, int expected) throws Exception {
        Object info = health.getConstructor().newInstance();
        set(info, "chargerAcOnline", ac);
        set(info, "chargerUsbOnline", usb);
        set(info, "chargerWirelessOnline", wireless);
        set(info, "maxChargingCurrentMicroamps", current);
        set(info, "maxChargingVoltageMicrovolts", voltage);
        int actual = (Integer) classify.invoke(null, info);
        if (actual != expected) throw new AssertionError(name + ": " + actual + " != " + expected);
        passed++;
        System.out.println("PASS " + name + " -> " + actual);
    }

    public static void main(String[] args) throws Exception {
        health = Class.forName("android.hardware.health.HealthInfo");
        Class<?> callback = Class.forName("com.android.server.BatteryService$AospHealthCallback");
        classify = callback.getMethod("getXmsromWiredHighVoltage", health);
        if ((Integer) classify.invoke(null, new Object[] {null}) != 0) throw new AssertionError("null");
        passed++;
        check("PC SDP 5V", false, true, false, 500000, 5000000, 0);
        check("ordinary DCP 5V", true, false, false, 2000000, 5000000, 0);
        check("HVDCP captured 9V", true, false, false, 1300000, 9000000, 1);
        check("unplug after HV", false, false, false, 1300000, 9000000, 0);
        check("cleared readings", false, false, false, 0, 0, 0);
        check("USB PD 9V", false, true, false, 2000000, 9000000, 1);
        check("wireless only", false, false, true, 2000000, 9000000, 0);
        check("missing current", true, false, false, 0, 9000000, 0);
        check("negative current", true, false, false, -1, 9000000, 0);
        check("missing voltage", true, false, false, 1300000, 0, 0);
        check("below threshold", true, false, false, 1300000, 5999999, 0);
        check("at threshold", true, false, false, 1300000, 6000000, 1);
        check("battery-side voltage rejected", true, false, false, 1300000, 4335000, 0);
        check("5V high current stays non-HV", true, false, false, 6000000, 5000000, 0);
        System.out.println("PASS_TOTAL=" + passed);
    }
}
