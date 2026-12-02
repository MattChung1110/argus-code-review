package shop;

import shop.util.Hasher;
import java.sql.*;

public class OrderDao {
    public ResultSet find(Connection c, String id) throws Exception {
        Statement s = c.createStatement();
        return s.executeQuery("SELECT * FROM orders WHERE id = '" + id + "'");
    }

    public void run(String name) throws Exception {
        Runtime.getRuntime().exec("convert " + name);
        try { Hasher.md5(name); } catch (Exception e) { e.printStackTrace(); }
    }
}
