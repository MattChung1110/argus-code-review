resource "aws_security_group_rule" "all" {
  cidr_blocks = ["0.0.0.0/0"]
}
resource "aws_s3_bucket" "data" {
  acl = "public-read"
}
