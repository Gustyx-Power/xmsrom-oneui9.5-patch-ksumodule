import com.android.tools.smali.dexlib2.DexFileFactory;
import com.android.tools.smali.dexlib2.iface.ClassDef;
import com.android.tools.smali.dexlib2.iface.DexFile;
import com.android.tools.smali.dexlib2.immutable.ImmutableDexFile;
import com.android.tools.smali.dexlib2.writer.pool.DexPool;
import java.io.File;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.HashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;

/** Replace exactly three classes while retaining every other original ClassDef. */
public final class DexOverlay {
    public static void main(String[] args) throws Exception {
        if (args.length != 3) throw new IllegalArgumentException("base.dex overlay.dex output.dex");
        DexFile base = DexFileFactory.loadDexFile(new File(args[0]), null);
        DexFile overlay = DexFileFactory.loadDexFile(new File(args[1]), null);
        Set<String> expected = Set.of(
            "Lcom/android/server/wm/ActivityStarter;",
            "Lcom/android/server/wm/ActivityTaskManagerService;",
            "Lcom/android/server/wm/ActivityTaskSupervisor;");
        Map<String, ClassDef> replacements = new HashMap<>();
        for (ClassDef cls : overlay.getClasses()) replacements.put(cls.getType(), cls);
        if (!replacements.keySet().equals(expected)) {
            throw new IllegalStateException("Unexpected overlay classes: " + replacements.keySet());
        }
        List<ClassDef> result = new ArrayList<>();
        Set<String> found = new HashSet<>();
        for (ClassDef cls : base.getClasses()) {
            ClassDef replacement = replacements.get(cls.getType());
            result.add(replacement == null ? cls : replacement);
            if (replacement != null) found.add(cls.getType());
        }
        if (!found.equals(expected)) throw new IllegalStateException("Missing original classes");
        DexPool.writeTo(args[2], new ImmutableDexFile(base.getOpcodes(), result));
        DexFile written = DexFileFactory.loadDexFile(new File(args[2]), null);
        if (written.getClasses().size() != base.getClasses().size()) {
            throw new IllegalStateException("Class inventory count changed");
        }
        System.out.println("Preserved class count: " + result.size() + "; replaced: " + found);
    }
}
