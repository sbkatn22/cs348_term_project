from flask import Flask, request, jsonify
from flask_cors import CORS
import psycopg2
from psycopg2.extras import RealDictCursor
from psycopg2 import sql
from psycopg2.extensions import ISOLATION_LEVEL_READ_COMMITTED, ISOLATION_LEVEL_REPEATABLE_READ, ISOLATION_LEVEL_SERIALIZABLE
from contextlib import contextmanager
import os
import re
from datetime import datetime

app = Flask(__name__)
CORS(app)

# Try to load config from file first, then fall back to environment variables
try:
    from config import DB_CONFIG as FILE_CONFIG
    DB_CONFIG = FILE_CONFIG.copy()
    print("Loaded database configuration from config.py")
except ImportError:
    # Database connection configuration from environment variables
    DB_CONFIG = {
        'dbname': os.getenv('DB_NAME', 'cs348'),
        'user': os.getenv('DB_USER', 'postgres'),
        'password': os.getenv('DB_PASSWORD', ''),
        'host': os.getenv('DB_HOST', 'localhost'),
        'port': os.getenv('DB_PORT', '5432')
    }
    print("Loaded database configuration from environment variables")

# Debug: Print database config (without password) on startup
print("Database Configuration:")
print(f"  Host: {DB_CONFIG['host']}")
print(f"  Port: {DB_CONFIG['port']}")
print(f"  Database: {DB_CONFIG['dbname']}")
print(f"  User: {DB_CONFIG['user']}")
print(f"  Password: {'*' * len(DB_CONFIG['password']) if DB_CONFIG['password'] else '(NOT SET)'}")

# ========== INPUT VALIDATION AND SANITIZATION ==========
# Constants for validation
MAX_STRING_LENGTH = 255
MAX_EMAIL_LENGTH = 100
MAX_NAME_LENGTH = 100
VALID_STATUSES = ['available', 'sold', 'cancelled']
VALID_ID_RANGE = (1, 2147483647)  # PostgreSQL INTEGER range

def validate_string(value, field_name, max_length=MAX_STRING_LENGTH, allow_empty=False):
    """Validate and sanitize string input"""
    if value is None:
        if allow_empty:
            return None
        raise ValueError(f"{field_name} is required")
    
    if not isinstance(value, str):
        raise ValueError(f"{field_name} must be a string")
    
    # Remove leading/trailing whitespace
    value = value.strip()
    
    if not allow_empty and not value:
        raise ValueError(f"{field_name} cannot be empty")
    
    if len(value) > max_length:
        raise ValueError(f"{field_name} exceeds maximum length of {max_length} characters")
    
    # Check for SQL injection patterns (basic check - parameterized queries are primary defense)
    dangerous_patterns = [
        r"(\b(SELECT|INSERT|UPDATE|DELETE|DROP|CREATE|ALTER|EXEC|EXECUTE|UNION|SCRIPT)\b)",
        r"(--|/\*|\*/|;|\|)",
    ]
    value_upper = value.upper()
    for pattern in dangerous_patterns:
        if re.search(pattern, value_upper, re.IGNORECASE):
            raise ValueError(f"{field_name} contains invalid characters")
    
    return value

def validate_email(email):
    """Validate email format"""
    if not email:
        raise ValueError("Email is required")
    
    email = validate_string(email, "Email", MAX_EMAIL_LENGTH)
    
    # Basic email format validation
    email_pattern = r'^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$'
    if not re.match(email_pattern, email):
        raise ValueError("Invalid email format")
    
    return email

def validate_integer(value, field_name, min_value=None, max_value=None):
    """Validate integer input"""
    if value is None:
        raise ValueError(f"{field_name} is required")
    
    try:
        int_value = int(value)
    except (ValueError, TypeError):
        raise ValueError(f"{field_name} must be a valid integer")
    
    if min_value is not None and int_value < min_value:
        raise ValueError(f"{field_name} must be at least {min_value}")
    
    if max_value is not None and int_value > max_value:
        raise ValueError(f"{field_name} must be at most {max_value}")
    
    return int_value

def validate_float(value, field_name, min_value=None, max_value=None):
    """Validate float input"""
    if value is None:
        raise ValueError(f"{field_name} is required")
    
    try:
        float_value = float(value)
    except (ValueError, TypeError):
        raise ValueError(f"{field_name} must be a valid number")
    
    if min_value is not None and float_value < min_value:
        raise ValueError(f"{field_name} must be at least {min_value}")
    
    if max_value is not None and float_value > max_value:
        raise ValueError(f"{field_name} must be at most {max_value}")
    
    return float_value

def validate_status(status):
    """Validate ticket status"""
    if status not in VALID_STATUSES:
        raise ValueError(f"Status must be one of: {', '.join(VALID_STATUSES)}")
    return status

def validate_date(date_string, field_name):
    """Validate date format (YYYY-MM-DD)"""
    if not date_string:
        raise ValueError(f"{field_name} is required")
    
    date_string = validate_string(date_string, field_name, 10)
    
    try:
        datetime.strptime(date_string, '%Y-%m-%d')
    except ValueError:
        raise ValueError(f"{field_name} must be in YYYY-MM-DD format")
    
    return date_string

def sanitize_error_message(error):
    """Sanitize error messages to prevent information leakage"""
    error_str = str(error)
    # Don't expose internal database errors to users
    if 'psycopg2' in error_str.lower() or 'database' in error_str.lower():
        return "A database error occurred. Please try again."
    return error_str

def get_db_connection():
    """Create and return a database connection"""
    try:
        # Check if password is missing
        password = DB_CONFIG.get('password', '')
        if not password:
            error_msg = (
                "Database password not configured. Please set DB_PASSWORD environment variable.\n"
                "For Windows PowerShell: $env:DB_PASSWORD='your_password'\n"
                "For Windows CMD: set DB_PASSWORD=your_password\n"
                "Then restart the Flask server."
            )
            print(f"ERROR: {error_msg}")
            raise ValueError(error_msg)
        
        conn = psycopg2.connect(**DB_CONFIG)
        return conn
    except psycopg2.OperationalError as e:
        error_msg = str(e)
        if "password" in error_msg.lower() or "authentication" in error_msg.lower():
            detailed_error = (
                f"Database authentication failed: {error_msg}\n"
                f"Current DB_USER: {DB_CONFIG['user']}\n"
                f"Password is set: {'Yes' if DB_CONFIG.get('password') else 'No'}\n"
                "Please verify your DB_PASSWORD environment variable is correct and restart the Flask server."
            )
            print(f"ERROR: {detailed_error}")
            raise ValueError(detailed_error)
        raise
    except Exception as e:
        print(f"Error connecting to database: {e}")
        raise

@contextmanager
def transaction(isolation_level=ISOLATION_LEVEL_READ_COMMITTED):
    """
    Context manager for database transactions with configurable isolation level.
    
    Args:
        isolation_level: PostgreSQL isolation level constant
            - ISOLATION_LEVEL_READ_COMMITTED (default): Each query sees only committed data
            - ISOLATION_LEVEL_REPEATABLE_READ: Prevents non-repeatable reads and phantom reads
            - ISOLATION_LEVEL_SERIALIZABLE: Highest isolation, prevents all anomalies
    
    Yields:
        Connection object that will be committed on success or rolled back on error
    
    Example:
        with transaction(ISOLATION_LEVEL_REPEATABLE_READ) as conn:
            cur = conn.cursor()
            cur.execute("SELECT ...")
            cur.execute("UPDATE ...")
            # Transaction commits automatically on exit
    """
    conn = None
    try:
        conn = get_db_connection()
        # Set isolation level
        conn.set_isolation_level(isolation_level)
        yield conn
        # Commit transaction if no exception occurred
        conn.commit()
    except Exception as e:
        if conn:
            conn.rollback()
        raise
    finally:
        if conn:
            conn.close()

def execute_query(query, params=None, fetch=True, conn=None):
    """
    Execute a query and return results.
    Uses parameterized queries to prevent SQL injection.
    
    Args:
        query: SQL query string or psycopg2.sql.Composable object
        params: Tuple or dict of parameters for the query
        fetch: Whether to fetch results (True) or return rowcount (False)
        conn: Optional existing connection (for use within transactions).
              If None, creates a new connection and commits/rolls back automatically.
    
    Returns:
        List of dictionaries (if fetch=True) or rowcount (if fetch=False)
    """
    should_close = False
    if conn is None:
        conn = get_db_connection()
        should_close = True
    
    try:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            # Support both string queries and psycopg2.sql.Composable objects
            if isinstance(query, sql.Composable):
                cur.execute(query, params)
            else:
                # Ensure query is a string and params are properly formatted
                if not isinstance(query, str):
                    raise ValueError("Query must be a string or psycopg2.sql.Composable")
                cur.execute(query, params)
            
            # Determine if this is a write operation (INSERT, UPDATE, DELETE)
            query_str = str(query) if isinstance(query, sql.Composable) else query
            query_upper = ' '.join(query_str.split()).upper()
            is_write_operation = any(query_upper.startswith(cmd) for cmd in ['INSERT', 'UPDATE', 'DELETE'])
            
            if fetch:
                result = cur.fetchall()
                # Commit write operations only if we're managing the connection
                if should_close and is_write_operation:
                    conn.commit()
                return [dict(row) for row in result]
            else:
                # For non-fetch operations, commit if it's a write operation and we're managing the connection
                if should_close and is_write_operation:
                    conn.commit()
                return cur.rowcount
    except psycopg2.Error as e:
        if should_close:
            conn.rollback()
        print(f"Database error executing query: {e}")
        raise
    except Exception as e:
        if should_close:
            conn.rollback()
        print(f"Error executing query: {e}")
        raise
    finally:
        if should_close:
            conn.close()

# ========== USERS ENDPOINTS ==========
@app.route('/api/users', methods=['GET'])
def get_users():
    """Get all users"""
    try:
        users = execute_query("SELECT user_id, name, email FROM Users ORDER BY user_id")
        return jsonify(users), 200
    except Exception as e:
        error_msg = sanitize_error_message(e)
        return jsonify({'error': error_msg}), 500

@app.route('/api/users', methods=['POST'])
def create_user():
    """Create a new user"""
    try:
        data = request.json
        if not data:
            return jsonify({'error': 'Request body is required'}), 400
        
        # Validate and sanitize inputs
        name = validate_string(data.get('name'), 'name', MAX_NAME_LENGTH)
        email = validate_email(data.get('email'))
    
        result = execute_query(
            "INSERT INTO Users (name, email) VALUES (%s, %s) RETURNING user_id, name, email",
            (name, email)
        )
        return jsonify(result[0]), 201
    except ValueError as e:
        return jsonify({'error': str(e)}), 400
    except Exception as e:
        error_msg = sanitize_error_message(e)
        return jsonify({'error': error_msg}), 500

# ========== EVENTS ENDPOINTS ==========
@app.route('/api/events', methods=['GET'])
def get_events():
    """Get all events"""
    try:
        events = execute_query("SELECT event_id, name, date, sport FROM Events ORDER BY event_id")
        return jsonify(events), 200
    except Exception as e:
        error_msg = sanitize_error_message(e)
        return jsonify({'error': error_msg}), 500

@app.route('/api/events', methods=['POST'])
def create_event():
    """Create a new event"""
    try:
        data = request.json
        if not data:
            return jsonify({'error': 'Request body is required'}), 400
        
        # Validate and sanitize inputs
        name = validate_string(data.get('name'), 'name', MAX_NAME_LENGTH)
        date = validate_date(data.get('date'), 'date')
        sport = validate_string(data.get('sport'), 'sport', MAX_STRING_LENGTH, allow_empty=True) if data.get('sport') else None
        
        # Use parameterized query with validated inputs
        result = execute_query(
            "INSERT INTO Events (name, date, sport) VALUES (%s, %s, %s) RETURNING event_id, name, date, sport",
            (name, date, sport)
        )
        return jsonify(result[0]), 201
    except ValueError as e:
        return jsonify({'error': str(e)}), 400
    except Exception as e:
        error_msg = sanitize_error_message(e)
        return jsonify({'error': error_msg}), 500

# ========== TICKETS ENDPOINTS ==========
@app.route('/api/tickets', methods=['GET'])
def get_tickets():
    """Get all tickets with related event and seller information"""
    try:
        tickets = execute_query("""
            SELECT 
                t.ticket_id,
                t.event_id,
                t.seller_id,
                t.price,
                t.status,
                e.name as event_name,
                e.date as event_date,
                e.sport,
                u.name as seller_name,
                u.email as seller_email
            FROM Tickets t
            LEFT JOIN Events e ON t.event_id = e.event_id
            LEFT JOIN Users u ON t.seller_id = u.user_id
            ORDER BY t.ticket_id
        """)
        return jsonify(tickets), 200
    except Exception as e:
        error_msg = sanitize_error_message(e)
        return jsonify({'error': error_msg}), 500

@app.route('/api/tickets', methods=['POST'])
def create_ticket():
    """
    Create a new ticket.
    Uses READ COMMITTED isolation level to ensure event and user validation
    and ticket creation happen atomically.
    """
    try:
        data = request.json
        if not data:
            return jsonify({'error': 'Request body is required'}), 400
        
        # Validate and sanitize inputs
        event_id = validate_integer(data.get('event_id'), 'event_id', min_value=VALID_ID_RANGE[0], max_value=VALID_ID_RANGE[1])
        seller_id = validate_integer(data.get('seller_id'), 'seller_id', min_value=VALID_ID_RANGE[0], max_value=VALID_ID_RANGE[1])
        price = validate_float(data.get('price'), 'price', min_value=0.0, max_value=999999.99)
        status = validate_status(data.get('status', 'available'))
        
        # Use transaction to ensure validation and insertion are atomic
        # READ COMMITTED: Each query sees only committed data, prevents dirty reads
        with transaction(ISOLATION_LEVEL_READ_COMMITTED) as conn:
            # Validate that event exists (using parameterized query)
            event_check = execute_query(
                "SELECT event_id FROM Events WHERE event_id = %s",
                (event_id,),
                conn=conn
            )
            if not event_check:
                return jsonify({'error': 'Event does not exist. Please select a valid event or create a new one.'}), 400
            
            # Validate that user exists (using parameterized query)
            user_check = execute_query(
                "SELECT user_id FROM Users WHERE user_id = %s",
                (seller_id,),
                conn=conn
            )
            if not user_check:
                return jsonify({'error': 'User does not exist. Please select a valid user or create a new one.'}), 400
            
            # Insert ticket within the same transaction
            result = execute_query(
                """INSERT INTO Tickets (event_id, seller_id, price, status) 
                   VALUES (%s, %s, %s, %s) 
                   RETURNING ticket_id, event_id, seller_id, price, status""",
                (event_id, seller_id, price, status),
                conn=conn
            )
            # Transaction commits automatically on successful exit from context manager
            return jsonify(result[0]), 201
    except ValueError as e:
        return jsonify({'error': str(e)}), 400
    except Exception as e:
        error_msg = sanitize_error_message(e)
        # Check for foreign key constraint violations
        if 'foreign key constraint' in str(e).lower():
            return jsonify({'error': 'Invalid reference. The selected event or user does not exist.'}), 400
        return jsonify({'error': error_msg}), 500

@app.route('/api/tickets/<int:ticket_id>', methods=['PUT'])
def update_ticket(ticket_id):
    """
    Update an existing ticket.
    Uses REPEATABLE READ isolation level when updating status to prevent double-booking.
    For other updates, uses READ COMMITTED.
    """
    try:
        # Validate ticket_id from URL
        ticket_id = validate_integer(ticket_id, 'ticket_id', min_value=VALID_ID_RANGE[0], max_value=VALID_ID_RANGE[1])
        
        data = request.json
        if not data:
            return jsonify({'error': 'Request body is required'}), 400
        
        # Build update query using psycopg2.sql for safer dynamic SQL construction
        # Only allow specific columns to be updated
        allowed_columns = {
            'event_id': lambda v: validate_integer(v, 'event_id', min_value=VALID_ID_RANGE[0], max_value=VALID_ID_RANGE[1]),
            'seller_id': lambda v: validate_integer(v, 'seller_id', min_value=VALID_ID_RANGE[0], max_value=VALID_ID_RANGE[1]),
            'price': lambda v: validate_float(v, 'price', min_value=0.0, max_value=999999.99),
            'status': lambda v: validate_status(v)
        }
        
        updates = []
        params = []
        is_status_update = False
        
        for column, validator in allowed_columns.items():
            if column in data and data[column] is not None:
                validated_value = validator(data[column])
                # Use psycopg2.sql.Identifier for column names (prevents SQL injection)
                updates.append(sql.SQL("{} = %s").format(sql.Identifier(column)))
                params.append(validated_value)
                if column == 'status':
                    is_status_update = True
        
        if not updates:
            return jsonify({'error': 'No valid fields to update'}), 400
        
        # Choose isolation level based on operation
        # REPEATABLE READ prevents non-repeatable reads and phantom reads
        # Critical for status updates to prevent double-booking (e.g., two users buying same ticket)
        isolation = ISOLATION_LEVEL_REPEATABLE_READ if is_status_update else ISOLATION_LEVEL_READ_COMMITTED
        
        # Use transaction to ensure atomic update
        with transaction(isolation) as conn:
            # If updating status, check current status first to prevent invalid transitions
            if is_status_update:
                current_ticket = execute_query(
                    "SELECT status FROM Tickets WHERE ticket_id = %s",
                    (ticket_id,),
                    conn=conn
                )
                if not current_ticket:
                    return jsonify({'error': 'Ticket not found'}), 404
                
                # Prevent invalid status transitions (e.g., can't change from 'sold' to 'available')
                current_status = current_ticket[0]['status']
                new_status = data.get('status')
                if current_status == 'sold' and new_status == 'available':
                    return jsonify({'error': 'Cannot change status from sold to available'}), 400
            
            # Build query using psycopg2.sql for safety
            query = sql.SQL("UPDATE Tickets SET {} WHERE ticket_id = %s RETURNING ticket_id, event_id, seller_id, price, status").format(
                sql.SQL(", ").join(updates)
            )
            params.append(ticket_id)
            
            result = execute_query(query, tuple(params), conn=conn)
            if result:
                # Transaction commits automatically on successful exit
                return jsonify(result[0]), 200
            else:
                return jsonify({'error': 'Ticket not found'}), 404
    except psycopg2.OperationalError as e:
        # Check if it's a serialization failure (can occur with REPEATABLE READ)
        if 'serialization' in str(e).lower() or 'deadlock' in str(e).lower():
            error_msg = sanitize_error_message(e)
            return jsonify({'error': 'Transaction conflict. Please try again.'}), 409
        raise
        # Handle serialization failures (can occur with REPEATABLE READ)
        error_msg = sanitize_error_message(e)
        return jsonify({'error': 'Transaction conflict. Please try again.'}), 409
    except ValueError as e:
        return jsonify({'error': str(e)}), 400
    except Exception as e:
        error_msg = sanitize_error_message(e)
        return jsonify({'error': error_msg}), 500

@app.route('/api/tickets/<int:ticket_id>', methods=['DELETE'])
def delete_ticket(ticket_id):
    """
    Delete a ticket.
    Uses READ COMMITTED isolation level to ensure the transaction check
    and deletion happen atomically (prevents race conditions where a transaction
    is created between the check and deletion).
    """
    try:
        # Validate ticket_id from URL
        ticket_id = validate_integer(ticket_id, 'ticket_id', min_value=VALID_ID_RANGE[0], max_value=VALID_ID_RANGE[1])
        
        # Use transaction to ensure check and delete are atomic
        with transaction(ISOLATION_LEVEL_READ_COMMITTED) as conn:
            # Check if ticket has transactions (using parameterized query)
            transactions = execute_query(
                "SELECT COUNT(*) as count FROM Transactions WHERE ticket_id = %s",
                (ticket_id,),
                conn=conn
            )
            
            if transactions[0]['count'] > 0:
                return jsonify({'error': 'Cannot delete ticket with existing transactions'}), 400
            
            # Delete ticket within the same transaction
            rows_affected = execute_query(
                "DELETE FROM Tickets WHERE ticket_id = %s",
                (ticket_id,),
                fetch=False,
                conn=conn
            )
            
            if rows_affected > 0:
                # Transaction commits automatically on successful exit
                return jsonify({'message': 'Ticket deleted successfully'}), 200
            else:
                return jsonify({'error': 'Ticket not found'}), 404
    except ValueError as e:
        return jsonify({'error': str(e)}), 400
    except Exception as e:
        error_msg = sanitize_error_message(e)
        return jsonify({'error': error_msg}), 500

@app.route('/api/tickets/<int:ticket_id>', methods=['GET'])
def get_ticket(ticket_id):
    """Get a single ticket by ID"""
    try:
        # Validate ticket_id from URL
        ticket_id = validate_integer(ticket_id, 'ticket_id', min_value=VALID_ID_RANGE[0], max_value=VALID_ID_RANGE[1])
        
        # Use parameterized query
        result = execute_query("""
            SELECT 
                t.ticket_id,
                t.event_id,
                t.seller_id,
                t.price,
                t.status,
                e.name as event_name,
                e.date as event_date,
                e.sport,
                u.name as seller_name,
                u.email as seller_email
            FROM Tickets t
            LEFT JOIN Events e ON t.event_id = e.event_id
            LEFT JOIN Users u ON t.seller_id = u.user_id
            WHERE t.ticket_id = %s
        """, (ticket_id,))
        
        if result:
            return jsonify(result[0]), 200
        else:
            return jsonify({'error': 'Ticket not found'}), 404
    except ValueError as e:
        return jsonify({'error': str(e)}), 400
    except Exception as e:
        error_msg = sanitize_error_message(e)
        return jsonify({'error': error_msg}), 500

# ========== REPORTS ENDPOINTS ==========
@app.route('/api/reports/tickets', methods=['GET'])
def get_ticket_report():
    """
    Generate a ticket report with filters.
    Uses READ COMMITTED isolation level to ensure consistent reads
    across the JOIN operations (prevents seeing partial updates).
    """
    try:
        # Get and validate filter parameters
        event_id = request.args.get('event_id')
        seller_id = request.args.get('seller_id')
        status = request.args.get('status')
        start_date = request.args.get('start_date')
        end_date = request.args.get('end_date')
        min_price = request.args.get('min_price')
        max_price = request.args.get('max_price')
        
        # Build the base query
        base_query = """
            SELECT 
                t.ticket_id,
                t.event_id,
                t.seller_id,
                t.price,
                t.status,
                e.name as event_name,
                e.date as event_date,
                e.sport,
                u.name as seller_name,
                u.email as seller_email
            FROM Tickets t
            LEFT JOIN Events e ON t.event_id = e.event_id
            LEFT JOIN Users u ON t.seller_id = u.user_id
            WHERE 1=1
        """
        
        # Build WHERE conditions using psycopg2.sql for safer construction
        conditions = []
        params = []
        
        if event_id:
            validated_event_id = validate_integer(event_id, 'event_id', min_value=VALID_ID_RANGE[0], max_value=VALID_ID_RANGE[1])
            conditions.append(sql.SQL("t.event_id = %s"))
            params.append(validated_event_id)
        
        if seller_id:
            validated_seller_id = validate_integer(seller_id, 'seller_id', min_value=VALID_ID_RANGE[0], max_value=VALID_ID_RANGE[1])
            conditions.append(sql.SQL("t.seller_id = %s"))
            params.append(validated_seller_id)
        
        if status:
            validated_status = validate_status(status)
            conditions.append(sql.SQL("t.status = %s"))
            params.append(validated_status)
        
        if start_date:
            validated_start_date = validate_date(start_date, 'start_date')
            conditions.append(sql.SQL("e.date >= %s"))
            params.append(validated_start_date)
        
        if end_date:
            validated_end_date = validate_date(end_date, 'end_date')
            conditions.append(sql.SQL("e.date <= %s"))
            params.append(validated_end_date)
        
        validated_min_price = None
        if min_price is not None:
            validated_min_price = validate_float(min_price, 'min_price', min_value=0.0, max_value=999999.99)
            conditions.append(sql.SQL("t.price >= %s"))
            params.append(validated_min_price)
        
        if max_price is not None:
            validated_max_price = validate_float(max_price, 'max_price', min_value=0.0, max_value=999999.99)
            # Validate that max_price >= min_price if both are provided
            if validated_min_price is not None and validated_max_price < validated_min_price:
                return jsonify({'error': 'max_price must be greater than or equal to min_price'}), 400
            conditions.append(sql.SQL("t.price <= %s"))
            params.append(validated_max_price)
        
        # Build final query using psycopg2.sql
        if conditions:
            where_clause = sql.SQL(" AND ").join(conditions)
            query = sql.SQL(base_query + " AND {} ORDER BY t.ticket_id").format(where_clause)
        else:
            query = sql.SQL(base_query + " ORDER BY t.ticket_id")
        
        # Use transaction for consistent reads across JOINs
        with transaction(ISOLATION_LEVEL_READ_COMMITTED) as conn:
            tickets = execute_query(query, tuple(params) if params else None, conn=conn)
        
        # Calculate statistics
        total_tickets = len(tickets)
        total_revenue = sum(float(t['price']) for t in tickets if t['status'] == 'sold')
        avg_price = sum(float(t['price']) for t in tickets) / total_tickets if total_tickets > 0 else 0
        
        status_counts = {}
        for ticket in tickets:
            status = ticket['status']
            status_counts[status] = status_counts.get(status, 0) + 1
        
        # Count tickets by event
        event_counts = {}
        for ticket in tickets:
            event_name = ticket.get('event_name', 'Unknown')
            event_counts[event_name] = event_counts.get(event_name, 0) + 1
        
        # Count tickets by seller
        seller_counts = {}
        for ticket in tickets:
            seller_name = ticket.get('seller_name', 'Unknown')
            seller_counts[seller_name] = seller_counts.get(seller_name, 0) + 1
        
        report = {
            'tickets': tickets,
            'statistics': {
                'total_tickets': total_tickets,
                'total_revenue': round(total_revenue, 2),
                'average_price': round(avg_price, 2),
                'status_breakdown': status_counts,
                'tickets_by_event': event_counts,
                'tickets_by_seller': seller_counts
            }
        }
        
        return jsonify(report), 200
    except ValueError as e:
        return jsonify({'error': str(e)}), 400
    except Exception as e:
        error_msg = sanitize_error_message(e)
        return jsonify({'error': error_msg}), 500

if __name__ == '__main__':
    app.run(debug=True, port=5000)