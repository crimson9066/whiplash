resource "aws_db_instance" "orders" {
  identifier              = "orders-prod"
  engine                  = "postgres"
  instance_class          = "db.r6g.large"
  allocated_storage       = 200
  deletion_protection     = true
  skip_final_snapshot     = false
  backup_retention_period = 14
}
