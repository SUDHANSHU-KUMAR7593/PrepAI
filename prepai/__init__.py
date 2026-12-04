"""PrepAI Django project initialization."""

try:
    import pymysql

    # Django 5.x expects mysqlclient >= 1.4.3 / 2.2.1; expose compatible version_info.
    pymysql.version_info = (2, 2, 1, "final", 0)
    pymysql.install_as_MySQLdb()
except ImportError:
    pass

