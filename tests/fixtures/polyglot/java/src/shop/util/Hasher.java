package shop.util;

import java.security.MessageDigest;

public class Hasher {
    public static byte[] md5(String s) throws Exception {
        return MessageDigest.getInstance("MD5").digest(s.getBytes());
    }
}
