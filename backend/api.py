import os
import time
import logging
import mysql.connector
from mysql.connector import pooling
from flask import Flask, request, jsonify
from wakeonlan import send_magic_packet
from ping3 import ping

app = Flask(__name__)

# Configure basic logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

# --- CONFIGURATION ---
# Pulls from environment variables, falls back to defaults for local/bare-metal testing
DB_CONFIG = {
    'user': os.environ.get('DB_USER', 'netcat'),
    'password': os.environ.get('DB_PASS', 'my-secret-password'),
    'host': os.environ.get('DB_HOST', 'mariadb'),
    'database': os.environ.get('DB_NAME', 'netcatdb'),
}

# Global connection pool
db_pool = None

def init_db():
    """Initialize the database schema and connection pool on startup."""
    global db_pool
    logger.info("Initializing Database...")
    
    # Retry logic: Wait for MariaDB to be ready
    for i in range(10):
        try:
            # 1. Connect without DB selected to create it if it doesn't exist
            conn = mysql.connector.connect(
                user=DB_CONFIG['user'],
                password=DB_CONFIG['password'],
                host=DB_CONFIG['host']
            )
            cursor = conn.cursor()
            cursor.execute(f"CREATE DATABASE IF NOT EXISTS {DB_CONFIG['database']}")
            cursor.close()
            conn.close()
            
            # 2. Initialize the Connection Pool
            db_pool = mysql.connector.pooling.MySQLConnectionPool(
                pool_name="netcat_pool",
                pool_size=5,  # Adjust based on expected concurrency
                pool_reset_session=True,
                **DB_CONFIG
            )
            
            # 3. Create tables using a connection from the pool
            pool_conn = db_pool.get_connection()
            cursor = pool_conn.cursor()
            create_table_sql = """
            CREATE TABLE IF NOT EXISTS devices (
                id VARCHAR(36) PRIMARY KEY,
                label VARCHAR(255) NOT NULL,
                mac VARCHAR(17),
                labelRef VARCHAR(500),
                colocation VARCHAR(100),
                type VARCHAR(100),
                tsIp VARCHAR(45),
                stdIp VARCHAR(45),
                last_seen TIMESTAMP NULL,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP
            );
            """
            cursor.execute(create_table_sql)
            pool_conn.commit()
            cursor.close()
            pool_conn.close()
            
            logger.info("Database and Connection Pool initialized successfully!")
            return
            
        except mysql.connector.Error as err:
            logger.warning(f"Database not ready yet (Attempt {i+1}/10): {err}")
            time.sleep(3)
            
    logger.error("Could not initialize database after multiple attempts.")
    exit(1) # Fail fast if DB cannot be reached

# --- ROUTES ---

@app.route('/api/devices', methods=['GET'])
def get_devices():
    conn = None
    try:
        conn = db_pool.get_connection()
        cursor = conn.cursor(dictionary=True)
        cursor.execute("SELECT * FROM devices")
        rows = cursor.fetchall()
        return jsonify(rows)
    except Exception as e:
        logger.error(f"Error fetching devices: {e}")
        return jsonify({"error": "Failed to fetch devices"}), 500
    finally:
        if conn and conn.is_connected():
            cursor.close()
            conn.close() # Returns connection to the pool

@app.route('/api/sync', methods=['POST'])
def sync_devices():
    devices = request.json
    if not devices:
        return jsonify({"success": True})

    conn = None
    try:
        conn = db_pool.get_connection()
        cursor = conn.cursor()
        
        sql = """
        INSERT INTO devices (id, label, mac, labelRef, colocation, type, tsIp, stdIp)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
        ON DUPLICATE KEY UPDATE
        label=VALUES(label), mac=VALUES(mac), labelRef=VALUES(labelRef),
        colocation=VALUES(colocation), type=VALUES(type),
        tsIp=VALUES(tsIp), stdIp=VALUES(stdIp)
        """
        
        data = [
            (d.get('id'), d.get('label'), d.get('mac'), d.get('labelRef'),
             d.get('colocation'), d.get('type'), d.get('tsIp'), d.get('stdIp'))
            for d in devices
        ]
            
        cursor.executemany(sql, data)
        conn.commit()
        return jsonify({"success": True})
    except Exception as e:
        logger.error(f"Sync Error: {e}")
        return jsonify({"success": False, "error": str(e)}), 500
    finally:
        if conn and conn.is_connected():
            cursor.close()
            conn.close()

@app.route('/api/wol', methods=['POST'])
def wake_device():
    data = request.json
    mac = data.get('mac')
    ts_ip = data.get('tsIp')
    
    if not mac:
        return jsonify({"error": "MAC required"}), 400

    # 1. Tailscale Priority
    if ts_ip:
        try:
            send_magic_packet(mac, ip_address=ts_ip, port=9)
            logger.info(f"WoL sent to Tailscale IP {ts_ip} for MAC {mac}")
        except Exception as e:
            logger.warning(f"Tailscale WoL failed for {mac}: {e}")

    # 2. Standard Broadcast
    try:
        send_magic_packet(mac)
        logger.info(f"Standard WoL broadcast sent for MAC {mac}")
        return jsonify({"status": "Magic Packet Sent"})
    except Exception as e:
        logger.error(f"Standard WoL failed for {mac}: {e}")
        return jsonify({"error": "Failed to send Magic Packet"}), 500

@app.route('/api/ping', methods=['POST'])
def ping_device():
    ip = request.json.get('ip')
    if not ip: 
        return jsonify({"status": "error", "message": "IP required"}), 400
    
    conn = None
    try:
        resp = ping(ip, timeout=1) 
        is_up = resp is not None and resp is not False
        
        if is_up:
            try:
                conn = db_pool.get_connection()
                cursor = conn.cursor()
                cursor.execute("UPDATE devices SET last_seen=NOW() WHERE tsIp=%s OR stdIp=%s", (ip, ip))
                conn.commit()
            except Exception as db_e:
                logger.error(f"Failed to update last_seen for {ip}: {db_e}")
            finally:
                if conn and conn.is_connected():
                    cursor.close()
                    conn.close()
                
        return jsonify({"ip": ip, "online": is_up, "latency": resp})
    except Exception as e:
        logger.error(f"Ping exception for {ip}: {e}")
        return jsonify({"ip": ip, "online": False, "error": str(e)})

if __name__ == '__main__':
    init_db()
    # Note: Use Gunicorn or Waitress for production instead of app.run
    app.run(host='0.0.0.0', port=1409, threaded=True)