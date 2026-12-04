from flask import Flask, render_template, request, redirect, url_for, session
import mysql.connector

app = Flask(__name__)
app.secret_key = "retail_store_secret_key"

def get_db_connection():
    return mysql.connector.connect(
        host="localhost",
        user="root",
        password="",  # <-- Replace with your MySQL root password
        database="retail_store_db"
    )

# --- LOGIN & LOGOUT ---
@app.route('/', methods=['GET', 'POST'])
@app.route('/login', methods=['GET', 'POST'])
def login():
    error = None
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']

        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        cursor.execute(
            "SELECT * FROM Staff_Accounts WHERE username = %s AND password = %s",
            (username, password)
        )
        user = cursor.fetchone()
        cursor.close()
        conn.close()

        if user:
            session['username'] = user['username']
            session['role'] = user['role']

            if user['role'] == 'admin':
                return redirect(url_for('admin_page'))
            elif user['role'] == 'inventory':
                return redirect(url_for('inventory_page'))
            elif user['role'] == 'checkout':
                return redirect(url_for('checkout_page'))
        else:
            error = "Invalid username or password!"

    return render_template('login.html', error=error)

@app.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('login'))

# --- 1. ADMIN PAGE ---
@app.route('/admin')
def admin_page():
    if session.get('role') != 'admin':
        return redirect(url_for('login'))

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    cursor.execute("SELECT COUNT(*) AS total_products FROM Item_Catalog")
    total_products = cursor.fetchone()['total_products']

    cursor.execute("SELECT COUNT(*) AS total_orders, COALESCE(SUM(total_amount), 0) AS total_revenue FROM Purchase_Bills")
    order_stats = cursor.fetchone()

    cursor.execute("SELECT * FROM Staff_Accounts")
    users = cursor.fetchall()

    cursor.close()
    conn.close()
    return render_template('admin.html', total_products=total_products, order_stats=order_stats, users=users)

# --- 2. INVENTORY PAGE ---
@app.route('/inventory')
def inventory_page():
    if session.get('role') not in ['inventory', 'admin']:
        return redirect(url_for('login'))

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    cursor.execute("SELECT * FROM Item_Catalog ORDER BY product_id ASC")
    products = cursor.fetchall()
    cursor.close()
    conn.close()
    return render_template('inventory.html', products=products)

@app.route('/add_product', methods=['POST'])
def add_product():
    if session.get('role') not in ['inventory', 'admin']:
        return redirect(url_for('login'))

    name = request.form['name']
    category = request.form['category']
    price = float(request.form['price'])
    stock = int(request.form['stock'])

    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute(
        "INSERT INTO Item_Catalog (name, category, price, stock) VALUES (%s, %s, %s, %s)",
        (name, category, price, stock)
    )
    conn.commit()
    cursor.close()
    conn.close()
    return redirect(url_for('inventory_page'))

@app.route('/delete_product/<int:product_id>')
def delete_product(product_id):
    if session.get('role') not in ['inventory', 'admin']:
        return redirect(url_for('login'))

    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("DELETE FROM Item_Catalog WHERE product_id = %s", (product_id,))
    conn.commit()
    cursor.close()
    conn.close()
    return redirect(url_for('inventory_page'))

# --- 3. CHECKOUT PAGE ---
@app.route('/checkout')
def checkout_page():
    if session.get('role') not in ['checkout', 'admin']:
        return redirect(url_for('login'))

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    cursor.execute("SELECT * FROM Item_Catalog WHERE stock > 0")
    products = cursor.fetchall()

    cursor.execute("SELECT * FROM Store_Buyers")
    customers = cursor.fetchall()

    cursor.execute("""
        SELECT Purchase_Bills.order_id, Store_Buyers.name AS customer_name, Item_Catalog.name AS product_name,
               Bill_Details.quantity, Purchase_Bills.total_amount, Purchase_Bills.order_date
        FROM Purchase_Bills
        JOIN Store_Buyers ON Purchase_Bills.customer_id = Store_Buyers.customer_id
        JOIN Bill_Details ON Purchase_Bills.order_id = Bill_Details.order_id
        JOIN Item_Catalog ON Bill_Details.product_id = Item_Catalog.product_id
        ORDER BY Purchase_Bills.order_id DESC
    """)
    orders = cursor.fetchall()

    cursor.close()
    conn.close()
    return render_template('checkout.html', products=products, customers=customers, orders=orders)

@app.route('/place_order', methods=['POST'])
def place_order():
    if session.get('role') not in ['checkout', 'admin']:
        return redirect(url_for('login'))

    customer_id = int(request.form['customer_id'])
    product_id = int(request.form['product_id'])
    quantity = int(request.form['quantity'])

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    cursor.execute("SELECT price, stock FROM Item_Catalog WHERE product_id = %s", (product_id,))
    product = cursor.fetchone()

    if product and product['stock'] >= quantity:
        total_amount = float(product['price']) * quantity
        cursor.execute(
            "INSERT INTO Purchase_Bills (customer_id, total_amount) VALUES (%s, %s)",
            (customer_id, total_amount)
        )
        order_id = cursor.lastrowid

        cursor.execute(
            "INSERT INTO Bill_Details (order_id, product_id, quantity, subtotal) VALUES (%s, %s, %s, %s)",
            (order_id, product_id, quantity, total_amount)
        )
        cursor.execute(
            "UPDATE Item_Catalog SET stock = stock - %s WHERE product_id = %s",
            (quantity, product_id)
        )
        conn.commit()

    cursor.close()
    conn.close()
    return redirect(url_for('checkout_page'))

if __name__ == '__main__':
    app.run(debug=True)