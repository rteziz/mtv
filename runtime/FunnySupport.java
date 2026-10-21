/** Helpers depend only on the documented ImmutableIntArray ABI. */
public final class FunnySupport {
    private FunnySupport() {}
    public static boolean arrayEquals(ImmutableIntArray a, ImmutableIntArray b) {
        if (a.length() != b.length()) return false;
        for (int i = 0; i < a.length(); ++i) if (a.get(i) != b.get(i)) return false;
        return true;
    }
}
