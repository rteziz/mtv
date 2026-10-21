import java.util.Arrays;

/** Local implementation of the ABI in project_spec; not the course's JAR. */
public final class ImmutableIntArray {
    private final int[] data;

    private ImmutableIntArray(int[] owned) { data = owned; }
    public static ImmutableIntArray of(int... elems) { return copyOf(elems); }
    public static ImmutableIntArray copyOf(int[] src) {
        return new ImmutableIntArray(Arrays.copyOf(src, src.length));
    }
    public int length() { return data.length; }
    public int get(int idx) { return data[idx]; }
    public ImmutableIntArray with(int idx, int value) {
        if (idx < 0) throw new ArrayIndexOutOfBoundsException(idx);
        if (idx == Integer.MAX_VALUE) throw new OutOfMemoryError("Array length exceeds JVM limit");
        int[] next = Arrays.copyOf(data, Math.max(data.length, idx + 1));
        next[idx] = value;
        return new ImmutableIntArray(next);
    }
}
