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

/** Replace exactly the caller-supplied existing classes; preserve the full inventory. */
public final class NowBarDexOverlay {
    private static Set<String> inventory(DexFile dex) {
        Set<String> types = new HashSet<>();
        for (ClassDef cls : dex.getClasses()) {
            if (!types.add(cls.getType())) {
                throw new IllegalStateException("Duplicate class: " + cls.getType());
            }
        }
        return types;
    }

    public static void main(String[] args) throws Exception {
        if (args.length < 4) {
            throw new IllegalArgumentException("base overlay output expected-type [expected-type ...]");
        }
        File source = new File(args[0]).getCanonicalFile();
        File patch = new File(args[1]).getCanonicalFile();
        File output = new File(args[2]).getCanonicalFile();
        if (output.exists() || output.equals(source) || output.equals(patch)) {
            throw new IllegalArgumentException("Output must be new and distinct");
        }
        Set<String> expected = new HashSet<>();
        for (int i = 3; i < args.length; i++) {
            String type = args[i];
            if (!type.startsWith("L") || !type.endsWith(";") || type.length() < 3
                    || !expected.add(type)) {
                throw new IllegalArgumentException("Invalid or duplicate expected type: " + type);
            }
        }
        DexFile base = DexFileFactory.loadDexFile(source, null);
        DexFile overlay = DexFileFactory.loadDexFile(patch, null);
        Set<String> baseTypes = inventory(base);
        if (!baseTypes.containsAll(expected)) {
            throw new IllegalStateException("Unknown replacement class");
        }
        Map<String, ClassDef> replacements = new HashMap<>();
        for (ClassDef cls : overlay.getClasses()) {
            if (replacements.put(cls.getType(), cls) != null) {
                throw new IllegalStateException("Duplicate overlay class: " + cls.getType());
            }
        }
        if (!replacements.keySet().equals(expected)) {
            throw new IllegalStateException("Overlay descriptors differ from exact expected set");
        }
        List<ClassDef> classes = new ArrayList<>();
        Set<String> replaced = new HashSet<>();
        for (ClassDef cls : base.getClasses()) {
            ClassDef replacement = replacements.get(cls.getType());
            if (replacement != null) {
                if (!replaced.add(cls.getType())) {
                    throw new IllegalStateException("Class replaced more than once: " + cls.getType());
                }
                classes.add(replacement);
            } else {
                classes.add(cls);
            }
        }
        if (!replaced.equals(expected) || classes.size() != baseTypes.size()) {
            throw new IllegalStateException("Replacement count or original inventory changed");
        }
        DexPool.writeTo(output.getPath(), new ImmutableDexFile(base.getOpcodes(), classes));
        DexFile written = DexFileFactory.loadDexFile(output, null);
        if (!inventory(written).equals(baseTypes)) {
            throw new IllegalStateException("Written class inventory changed");
        }
        System.out.println("Preserved " + classes.size() + " classes; replaced " + replaced.size());
    }
}
