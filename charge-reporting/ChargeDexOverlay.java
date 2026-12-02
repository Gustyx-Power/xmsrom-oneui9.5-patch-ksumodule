import com.android.tools.smali.dexlib2.DexFileFactory;
import com.android.tools.smali.dexlib2.iface.ClassDef;
import com.android.tools.smali.dexlib2.iface.DexFile;
import com.android.tools.smali.dexlib2.immutable.ImmutableDexFile;
import com.android.tools.smali.dexlib2.writer.pool.DexPool;
import java.io.File;
import java.util.ArrayList;
import java.util.List;

/** Replace only the audited AOSP health callback, preserving other ClassDefs. */
public final class ChargeDexOverlay {
    public static void main(String[] args) throws Exception {
        if (args.length != 3) throw new IllegalArgumentException("base.dex overlay.dex output.dex");
        DexFile base = DexFileFactory.loadDexFile(new File(args[0]), null);
        DexFile overlay = DexFileFactory.loadDexFile(new File(args[1]), null);
        String expected = "Lcom/android/server/BatteryService$AospHealthCallback;";
        if (overlay.getClasses().size() != 1) throw new IllegalStateException("Expected one class");
        ClassDef replacement = overlay.getClasses().iterator().next();
        if (!replacement.getType().equals(expected)) throw new IllegalStateException("Unexpected class");
        List<ClassDef> result = new ArrayList<>();
        int found = 0;
        for (ClassDef cls : base.getClasses()) {
            if (cls.getType().equals(expected)) { result.add(replacement); found++; }
            else result.add(cls);
        }
        if (found != 1) throw new IllegalStateException("Missing or duplicate callback");
        DexPool.writeTo(args[2], new ImmutableDexFile(base.getOpcodes(), result));
        DexFile written = DexFileFactory.loadDexFile(new File(args[2]), null);
        if (written.getClasses().size() != base.getClasses().size()) {
            throw new IllegalStateException("Class count changed");
        }
        System.out.println("Preserved class count: " + result.size() + "; replaced: " + expected);
    }
}
