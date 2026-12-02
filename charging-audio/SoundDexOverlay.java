import com.android.tools.smali.dexlib2.DexFileFactory;
import com.android.tools.smali.dexlib2.iface.ClassDef;
import com.android.tools.smali.dexlib2.iface.DexFile;
import com.android.tools.smali.dexlib2.immutable.ImmutableDexFile;
import com.android.tools.smali.dexlib2.writer.pool.DexPool;
import java.io.File;
import java.util.ArrayList;
import java.util.List;

/** Preserve every original class except the single audited sound class. */
public final class SoundDexOverlay {
    public static void main(String[] args) throws Exception {
        if (args.length != 3) throw new IllegalArgumentException("base overlay output");
        DexFile base = DexFileFactory.loadDexFile(new File(args[0]), null);
        DexFile overlay = DexFileFactory.loadDexFile(new File(args[1]), null);
        String expected = "Lcom/android/systemui/power/sound/ChargingSound;";
        if (overlay.getClasses().size() != 1) throw new IllegalStateException("Expected one class");
        ClassDef replacement = overlay.getClasses().iterator().next();
        if (!replacement.getType().equals(expected)) throw new IllegalStateException("Wrong class");
        List<ClassDef> classes = new ArrayList<>();
        int found = 0;
        for (ClassDef cls : base.getClasses()) {
            if (cls.getType().equals(expected)) { classes.add(replacement); found++; }
            else classes.add(cls);
        }
        if (found != 1) throw new IllegalStateException("Missing or duplicate sound class");
        DexPool.writeTo(args[2], new ImmutableDexFile(base.getOpcodes(), classes));
        DexFile written = DexFileFactory.loadDexFile(new File(args[2]), null);
        if (written.getClasses().size() != base.getClasses().size()) {
            throw new IllegalStateException("Changed class inventory");
        }
        System.out.println("Preserved " + classes.size() + " classes; replaced " + expected);
    }
}
