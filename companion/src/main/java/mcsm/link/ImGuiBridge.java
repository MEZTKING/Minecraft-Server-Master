package mcsm.link;

import java.lang.reflect.Constructor;
import java.lang.reflect.Field;
import java.lang.reflect.Method;

/**
 * Dynamic, zero-compile-dependency bridge to Flashback's shaded ImGui library (e.g. {@code imgui.moulberry90}).
 *
 * <p>Discovers the shaded ImGui package at runtime from {@code ReplayUI.font}'s field type, then
 * caches every {@link Method} once so per-frame UI rendering performs no reflection lookups.
 */
public final class ImGuiBridge {
    private static volatile boolean initAttempted;
    private static volatile boolean ready;

    private static Class<?> cImGui;
    private static Class<?> cImString;
    private static Constructor<?> ctorImStringCap;
    private static Method mImStringGet;
    private static Method mImStringSet;

    private static Method mBegin;
    private static Method mEnd;
    private static Method mSetNextWindowSize;
    private static Method mSetNextItemWidth;
    private static Method mBeginTabBar;
    private static Method mEndTabBar;
    private static Method mBeginTabItem;
    private static Method mEndTabItem;
    private static Method mBeginMenu;
    private static Method mEndMenu;
    private static Method mMenuItem;
    private static Method mBeginChild;
    private static Method mEndChild;
    private static Method mText;
    private static Method mTextUnformatted;
    private static Method mTextColored;
    private static Method mTextWrapped;
    private static Method mIsItemHovered;
    private static Method mBeginTooltip;
    private static Method mEndTooltip;
    private static Method mPushTextWrapPos;
    private static Method mPopTextWrapPos;
    private static Method mSeparator;
    private static Method mSameLine;
    private static Method mButton;
    private static Method mSmallButton;
    private static Method mCheckbox;
    private static Method mSliderFloat;
    private static Method mDragFloat;
    private static Method mColorEdit3;
    private static Method mInputText;
    private static Method mInputTextMultiline;
    private static Method mSelectable;
    private static Method mProgressBar;
    private static Method mPushStyleColor;
    private static Method mPopStyleColor;
    private static Method mPushIDInt;
    private static Method mPopID;
    private static Method mGetIO;
    private static Method mIsMouseClicked;
    private static Method mIsMouseDown;
    private static Method mIsKeyPressed;
    private static Method mIoMouseWheel;
    private static Method mIoKeyCtrl;
    private static Method mIoKeyShift;
    private static Method mIoKeyAlt;
    private static Method mIoWantTextInput;
    private static Method mIoDisplaySizeX;
    private static Method mIoDisplaySizeY;
    private static Method mGetBackgroundDrawList;

    private ImGuiBridge() {}

    public static boolean ensureInit() {
        if (initAttempted) return ready;
        synchronized (ImGuiBridge.class) {
            if (initAttempted) return ready;
            initAttempted = true;
            try {
                String pkg = detectImGuiPackage();
                cImGui = Class.forName(pkg + ".ImGui");
                cImString = Class.forName(pkg + ".type.ImString");
                ctorImStringCap = cImString.getConstructor(int.class);
                mImStringGet = cImString.getMethod("get");
                mImStringSet = cImString.getMethod("set", String.class);

                mBegin = cImGui.getMethod("begin", String.class);
                mEnd = cImGui.getMethod("end");
                mSetNextWindowSize = cImGui.getMethod("setNextWindowSize", float.class, float.class, int.class);
                mSetNextItemWidth = cImGui.getMethod("setNextItemWidth", float.class);
                mBeginTabBar = cImGui.getMethod("beginTabBar", String.class);
                mEndTabBar = cImGui.getMethod("endTabBar");
                mBeginTabItem = cImGui.getMethod("beginTabItem", String.class);
                mEndTabItem = cImGui.getMethod("endTabItem");
                mBeginMenu = cImGui.getMethod("beginMenu", String.class);
                mEndMenu = cImGui.getMethod("endMenu");
                mMenuItem = cImGui.getMethod("menuItem", String.class);
                mBeginChild = cImGui.getMethod("beginChild", String.class, float.class, float.class, boolean.class);
                mEndChild = cImGui.getMethod("endChild");
                mText = cImGui.getMethod("text", String.class);
                try { mTextUnformatted = cImGui.getMethod("textUnformatted", String.class); } catch (Throwable ignored) {}
                mTextColored = cImGui.getMethod("textColored", float.class, float.class, float.class, float.class, String.class);
                mTextWrapped = cImGui.getMethod("textWrapped", String.class);
                try {
                    mIsItemHovered = cImGui.getMethod("isItemHovered");
                    mBeginTooltip = cImGui.getMethod("beginTooltip");
                    mEndTooltip = cImGui.getMethod("endTooltip");
                    mPushTextWrapPos = cImGui.getMethod("pushTextWrapPos", float.class);
                    mPopTextWrapPos = cImGui.getMethod("popTextWrapPos");
                } catch (Throwable ignored) {}
                mSeparator = cImGui.getMethod("separator");
                mSameLine = cImGui.getMethod("sameLine");
                mButton = cImGui.getMethod("button", String.class);
                mSmallButton = cImGui.getMethod("smallButton", String.class);
                mCheckbox = cImGui.getMethod("checkbox", String.class, boolean.class);
                mSliderFloat = cImGui.getMethod("sliderFloat", String.class, float[].class, float.class, float.class);
                mDragFloat = cImGui.getMethod("dragFloat", String.class, float[].class, float.class);
                mColorEdit3 = cImGui.getMethod("colorEdit3", String.class, float[].class);
                mInputText = cImGui.getMethod("inputText", String.class, cImString);
                mInputTextMultiline = cImGui.getMethod("inputTextMultiline", String.class, cImString, float.class, float.class);
                mSelectable = cImGui.getMethod("selectable", String.class, boolean.class);
                try {
                    mProgressBar = cImGui.getMethod("progressBar", float.class, float.class, float.class, String.class);
                    mPushStyleColor = cImGui.getMethod("pushStyleColor", int.class, float.class, float.class, float.class, float.class);
                    mPopStyleColor = cImGui.getMethod("popStyleColor");
                } catch (Throwable ignored) {}
                mPushIDInt = cImGui.getMethod("pushID", int.class);
                mPopID = cImGui.getMethod("popID");
                try {
                    mGetIO = cImGui.getMethod("getIO");
                    mIsMouseClicked = cImGui.getMethod("isMouseClicked", int.class);
                    mIsMouseDown = cImGui.getMethod("isMouseDown", int.class);
                    mIsKeyPressed = cImGui.getMethod("isKeyPressed", int.class, boolean.class);
                    Class<?> cIO = Class.forName(pkg + ".ImGuiIO");
                    mIoMouseWheel = cIO.getMethod("getMouseWheel");
                    mIoKeyCtrl = cIO.getMethod("getKeyCtrl");
                    mIoKeyShift = cIO.getMethod("getKeyShift");
                    mIoKeyAlt = cIO.getMethod("getKeyAlt");
                    mIoWantTextInput = cIO.getMethod("getWantTextInput");
                    try {
                        mIoDisplaySizeX = cIO.getMethod("getDisplaySizeX");
                        mIoDisplaySizeY = cIO.getMethod("getDisplaySizeY");
                    } catch (Throwable ignored) {}
                    try {
                        mGetBackgroundDrawList = cImGui.getMethod("getBackgroundDrawList");
                    } catch (Throwable ignored) {}
                } catch (Throwable ignored) {}

                ready = true;
            } catch (Throwable t) {
                System.err.println("[mcsm-link] ImGui bridge init failed: " + t);
                ready = false;
            }
            return ready;
        }
    }

    private static String detectImGuiPackage() throws ReflectiveOperationException {
        try {
            Class<?> ui = Class.forName("com.moulberry.flashback.editor.ui.ReplayUI");
            Field f = ui.getField("font");
            String pkg = f.getType().getPackageName();
            if (pkg != null && !pkg.isEmpty()) return pkg;
        } catch (Throwable ignored) {}
        return "imgui.moulberry90";
    }

    public static boolean isReady() {
        return ready;
    }

    public static Object newImString(int cap, String initial) {
        try {
            Object s = ctorImStringCap.newInstance(cap);
            if (initial != null) mImStringSet.invoke(s, initial);
            return s;
        } catch (Throwable t) {
            throw new RuntimeException(t);
        }
    }

    public static String getImString(Object imStr) {
        try {
            return (String) mImStringGet.invoke(imStr);
        } catch (Throwable t) {
            return "";
        }
    }

    public static void setImString(Object imStr, String val) {
        try {
            mImStringSet.invoke(imStr, val == null ? "" : val);
        } catch (Throwable ignored) {}
    }

    public static void setNextWindowSizeFirstUse(float w, float h) {
        // ImGuiCond_FirstUseEver = 1 << 2 = 4
        callVoid(mSetNextWindowSize, w, h, 4);
    }

    public static void setNextItemWidth(float w) { callVoid(mSetNextItemWidth, w); }
    public static boolean begin(String title) { return callBool(mBegin, title); }
    public static void end() { callVoid(mEnd); }
    public static boolean beginTabBar(String id) { return callBool(mBeginTabBar, id); }
    public static void endTabBar() { callVoid(mEndTabBar); }
    public static boolean beginTabItem(String label) { return callBool(mBeginTabItem, label); }
    public static void endTabItem() { callVoid(mEndTabItem); }
    public static boolean beginMenu(String label) { return callBool(mBeginMenu, label); }
    public static void endMenu() { callVoid(mEndMenu); }
    public static boolean menuItem(String label) { return callBool(mMenuItem, label); }
    public static boolean beginChild(String id, float w, float h, boolean border) { return callBool(mBeginChild, id, w, h, border); }
    public static void endChild() { callVoid(mEndChild); }
    public static void text(String s) {
        if (mTextUnformatted != null) callVoid(mTextUnformatted, s == null ? "" : s);
        else callVoid(mText, s == null ? "" : s.replace("%", "%%"));
    }
    public static void textColored(float r, float g, float b, float a, String s) {
        callVoid(mTextColored, r, g, b, a, s == null ? "" : s.replace("%", "%%"));
    }
    public static void textWrapped(String s) {
        callVoid(mTextWrapped, s == null ? "" : s.replace("%", "%%"));
    }
    public static void separator() { callVoid(mSeparator); }
    public static void sameLine() { callVoid(mSameLine); }
    public static boolean button(String label) {
        boolean clicked = callBool(mButton, label);
        maybeShowTooltip(label);
        return clicked;
    }
    public static boolean smallButton(String label) {
        boolean clicked = callBool(mSmallButton, label);
        maybeShowTooltip(label);
        return clicked;
    }
    public static boolean checkbox(String label, boolean active) {
        boolean toggled = callBool(mCheckbox, label, active);
        maybeShowTooltip(label);
        return toggled;
    }
    public static boolean isItemHovered() {
        return mIsItemHovered != null && callBool(mIsItemHovered);
    }
    public static void tooltip(String tip) {
        if (tip == null || tip.isEmpty() || mIsItemHovered == null || mBeginTooltip == null || mEndTooltip == null) return;
        try {
            if (callBool(mIsItemHovered)) {
                callVoid(mBeginTooltip);
                if (mPushTextWrapPos != null) callVoid(mPushTextWrapPos, 310f);
                text(tip);
                if (mPopTextWrapPos != null) callVoid(mPopTextWrapPos);
                callVoid(mEndTooltip);
            }
        } catch (Throwable ignored) {}
    }
    private static void maybeShowTooltip(String label) {
        String tip = UiTooltips.forLabel(label);
        if (!tip.isEmpty()) tooltip(tip);
    }
    public static boolean sliderFloat(String label, float[] v, float min, float max) { return callBool(mSliderFloat, label, v, min, max); }
    public static boolean dragFloat(String label, float[] v, float speed) { return callBool(mDragFloat, label, v, speed); }
    public static boolean colorEdit3(String label, float[] rgb) { return callBool(mColorEdit3, label, rgb); }
    public static boolean inputText(String label, Object imStr) { return callBool(mInputText, label, imStr); }
    public static boolean inputTextMultiline(String label, Object imStr, float w, float h) { return callBool(mInputTextMultiline, label, imStr, w, h); }
    public static boolean selectable(String label, boolean selected) { return callBool(mSelectable, label, selected); }

    /** Renders a coloured horizontal level/progress bar (e.g. live audio loudness VU meter). */
    public static void progressBar(float fraction, float width, float height, String overlay, float r, float g, float b) {
        float f = Math.max(0.0f, Math.min(1.0f, fraction));
        String ov = overlay == null ? "" : overlay;
        if (mProgressBar != null) {
            boolean pushed = false;
            try {
                if (mPushStyleColor != null && mPopStyleColor != null) {
                    // ImGuiCol_PlotHistogram = 42 in Dear ImGui 1.89+
                    mPushStyleColor.invoke(null, 42, r, g, b, 1.0f);
                    pushed = true;
                }
                mProgressBar.invoke(null, f, width, height, ov);
            } catch (Throwable ignored) {
                textColored(r, g, b, 1.0f, ov);
            } finally {
                if (pushed) {
                    try { mPopStyleColor.invoke(null); } catch (Throwable ignored) {}
                }
            }
            return;
        }
        int filled = Math.round(f * 18.0f);
        StringBuilder sb = new StringBuilder("[");
        for (int i = 0; i < 18; i++) sb.append(i < filled ? '|' : '.');
        sb.append("] ").append(ov);
        textColored(r, g, b, 1.0f, sb.toString());
    }

    public static void pushID(int id) { callVoid(mPushIDInt, id); }
    public static void popID() { callVoid(mPopID); }

    public static boolean isMouseClicked(int button) {
        return mIsMouseClicked != null && callBool(mIsMouseClicked, button);
    }

    public static boolean isMouseDown(int button) {
        return mIsMouseDown != null && callBool(mIsMouseDown, button);
    }

    public static float getMouseWheel() {
        if (mGetIO == null || mIoMouseWheel == null) return 0f;
        try {
            Object io = mGetIO.invoke(null);
            return io == null ? 0f : (float) mIoMouseWheel.invoke(io);
        } catch (Throwable ignored) { return 0f; }
    }

    public static boolean isCtrlDown() { return ioFlag(mIoKeyCtrl); }
    public static boolean isShiftDown() { return ioFlag(mIoKeyShift); }
    public static boolean isAltDown() { return ioFlag(mIoKeyAlt); }
    public static boolean wantTextInput() { return ioFlag(mIoWantTextInput); }

    public static boolean isKeyPressed(int key) {
        return mIsKeyPressed != null && callBool(mIsKeyPressed, key, false);
    }

    public static Object getBackgroundDrawList() {
        if (mGetBackgroundDrawList == null) return null;
        try { return mGetBackgroundDrawList.invoke(null); } catch (Throwable ignored) { return null; }
    }

    public static float getDisplayWidth() {
        if (mGetIO == null || mIoDisplaySizeX == null) return 0f;
        try {
            Object io = mGetIO.invoke(null);
            return io == null ? 0f : (float) mIoDisplaySizeX.invoke(io);
        } catch (Throwable ignored) { return 0f; }
    }

    public static float getDisplayHeight() {
        if (mGetIO == null || mIoDisplaySizeY == null) return 0f;
        try {
            Object io = mGetIO.invoke(null);
            return io == null ? 0f : (float) mIoDisplaySizeY.invoke(io);
        } catch (Throwable ignored) { return 0f; }
    }

    private static boolean ioFlag(Method m) {
        if (mGetIO == null || m == null) return false;
        try {
            Object io = mGetIO.invoke(null);
            return io != null && (boolean) m.invoke(io);
        } catch (Throwable ignored) { return false; }
    }

    private static void callVoid(Method m, Object... args) {
        try {
            m.invoke(null, args);
        } catch (Throwable t) {
            throw new RuntimeException(t);
        }
    }

    private static boolean callBool(Method m, Object... args) {
        try {
            return (boolean) m.invoke(null, args);
        } catch (Throwable t) {
            throw new RuntimeException(t);
        }
    }
}
