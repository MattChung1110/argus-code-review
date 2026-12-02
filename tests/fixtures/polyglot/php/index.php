<?php
namespace App;

use App\Lib\Mailer;
require_once __DIR__ . '/lib/Mailer.php';

$id = $_GET['id'];
$rows = mysqli_query($db, "SELECT * FROM users WHERE id = $id");
echo $_GET['name'];
include($_GET['page']);
$data = unserialize($_COOKIE['cart']);
system("ls " . $id);
