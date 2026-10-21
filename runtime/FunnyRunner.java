import java.lang.reflect.InvocationTargetException;
import java.lang.reflect.Method;
import java.lang.reflect.Modifier;
import java.util.Arrays;

/** CLI bridge: java ClassName functionName 12 '[1,2,3]' true. */
public final class FunnyRunner {
    private FunnyRunner() {}

    private static Object argument(String value, Class<?> type) {
        if (type == int.class) return Integer.valueOf(value);
        if (type == boolean.class) {
            if (!value.equals("true") && !value.equals("false"))
                throw new IllegalArgumentException("Expected true or false");
            return Boolean.valueOf(value);
        }
        if (type == ImmutableIntArray.class) {
            value = value.trim();
            if (!value.startsWith("[") || !value.endsWith("]"))
                throw new IllegalArgumentException("Expected [integer,...]");
            String body = value.substring(1, value.length() - 1).trim();
            String[] parts = body.isEmpty() ? new String[0] : body.split(",", -1);
            int[] data = new int[parts.length];
            for (int i = 0; i < parts.length; ++i) data[i] = Integer.parseInt(parts[i].trim());
            return ImmutableIntArray.copyOf(data);
        }
        throw new IllegalArgumentException("Unsupported parameter type " + type);
    }

    public static void launch(String className, String[] args) throws Exception {
        if (args.length == 0) throw new IllegalArgumentException("Usage: java " + className + " FUNCTION ARG...");
        Method selected = null;
        for (Method method : Class.forName(className).getDeclaredMethods()) {
            if (method.getName().equals(args[0]) && Modifier.isStatic(method.getModifiers())
                    && method.getParameterCount() == args.length - 1
                    && !(method.getParameterCount() == 1 && method.getParameterTypes()[0] == String[].class)) {
                selected = method;
                break;
            }
        }
        if (selected == null) throw new IllegalArgumentException("Unknown function or wrong argument count: " + args[0]);
        Object[] converted = new Object[args.length - 1];
        for (int i = 0; i < converted.length; ++i) converted[i] = argument(args[i + 1], selected.getParameterTypes()[i]);
        Object result;
        try { result = selected.invoke(null, converted); }
        catch (InvocationTargetException error) {
            Throwable cause = error.getCause();
            if (cause instanceof Exception) throw (Exception) cause;
            if (cause instanceof Error) throw (Error) cause;
            throw error;
        }
        if (result instanceof ImmutableIntArray) {
            ImmutableIntArray array = (ImmutableIntArray) result;
            int[] values = new int[array.length()];
            for (int i = 0; i < values.length; ++i) values[i] = array.get(i);
            System.out.println(Arrays.toString(values));
        } else if (result instanceof int[]) System.out.println(Arrays.toString((int[]) result));
        else System.out.println(result);
    }
}
