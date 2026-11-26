
import streamlit as st
import pandas as pd
import numpy as np
import sqlite3
import hashlib
import secrets
import uuid
import plotly.express as px

from pathlib import Path
from datetime import datetime

from sklearn.model_selection import train_test_split
from sklearn.preprocessing import StandardScaler, MinMaxScaler, OneHotEncoder
from sklearn.compose import ColumnTransformer
from sklearn.pipeline import Pipeline

try:
    from pypdf import PdfReader
except ImportError:
    PdfReader = None

try:
    from docx import Document
except ImportError:
    Document = None

try:
    from pptx import Presentation
except ImportError:
    Presentation = None


# ==========================================================
# 1. CONFIGURATION
# ==========================================================

st.set_page_config(
    page_title="Tool Neural Network",
    page_icon="🧠",
    layout="wide",
    initial_sidebar_state="expanded"
)

BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "tool_neural_network.db"
UPLOAD_DIR = BASE_DIR / "uploads"
UPLOAD_DIR.mkdir(exist_ok=True)


# ==========================================================
# 2. DARK THEME
# ==========================================================

st.markdown("""
<style>
.stApp {
    background-color: #0B1120;
    color: #FFFFFF;
}

[data-testid="stHeader"] {
    background-color: #0B1120;
}

section[data-testid="stSidebar"] {
    background-color: #111827;
    border-right: 1px solid #334155;
}

.stApp h1,
.stApp h2,
.stApp h3,
.stApp h4,
.stApp p,
.stApp label,
.stApp li {
    color: #FFFFFF;
}

.stTextInput input,
.stNumberInput input,
.stTextArea textarea {
    background-color: #FFFFFF !important;
    color: #111827 !important;
    border: 1px solid #64748B !important;
    border-radius: 8px !important;
}

.stTextInput input::placeholder,
.stTextArea textarea::placeholder {
    color: #64748B !important;
}

div[data-baseweb="select"] > div {
    background-color: #FFFFFF !important;
    color: #111827 !important;
}

div[data-baseweb="select"] * {
    color: #111827 !important;
}

div[role="listbox"],
div[role="option"] {
    background-color: #FFFFFF !important;
    color: #111827 !important;
}

.stButton > button,
.stDownloadButton > button,
.stFormSubmitButton > button {
    background: linear-gradient(90deg, #2563EB, #7C3AED) !important;
    color: #FFFFFF !important;
    border: none !important;
    border-radius: 10px !important;
    font-weight: 700 !important;
    min-height: 44px !important;
}

.stButton > button p,
.stDownloadButton > button p,
.stFormSubmitButton > button p,
.stFormSubmitButton > button span {
    color: #FFFFFF !important;
}

.stFormSubmitButton > button {
    width: 100% !important;
    min-height: 52px !important;
    font-size: 17px !important;
}

div[data-testid="stFileUploader"] {
    background-color: #FFFFFF !important;
    border: 2px dashed #2563EB !important;
    border-radius: 12px !important;
    padding: 12px !important;
}

div[data-testid="stFileUploader"] * {
    color: #111827 !important;
}

div[data-testid="stMetric"] {
    background-color: #172238;
    border: 1px solid #334155;
    border-radius: 12px;
    padding: 15px;
}

div[data-testid="stMetric"] label,
div[data-testid="stMetric"] [data-testid="stMetricValue"] {
    color: #FFFFFF !important;
}

div[data-testid="stAlert"] {
    background-color: #FFFFFF !important;
}

div[data-testid="stAlert"] p,
div[data-testid="stAlert"] span,
div[data-testid="stAlert"] div {
    color: #111827 !important;
}

details {
    background-color: #172238;
    border: 1px solid #334155;
    border-radius: 9px;
}

button[data-baseweb="tab"] {
    color: #FFFFFF !important;
}

hr {
    border-color: #334155;
}
</style>
""", unsafe_allow_html=True)


# ==========================================================
# 3. DATABASE
# ==========================================================

def get_connection():
    conn = sqlite3.connect(DB_PATH, timeout=30)
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def table_columns(conn, table):
    return {
        row[1]
        for row in conn.execute(
            f'PRAGMA table_info("{table}")'
        ).fetchall()
    }


def ensure_column(conn, table, column, definition):
    if column not in table_columns(conn, table):
        conn.execute(
            f'ALTER TABLE "{table}" ADD COLUMN "{column}" {definition}'
        )


def initialize_database():
    conn = get_connection()

    conn.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT,
            username TEXT UNIQUE,
            email TEXT UNIQUE,
            password_hash TEXT,
            salt TEXT,
            created_at TEXT
        )
    """)

    conn.execute("""
        CREATE TABLE IF NOT EXISTS listings (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER,
            owner_id INTEGER,
            title TEXT,
            category TEXT,
            description TEXT,
            location TEXT,
            price REAL,
            listing_type TEXT,
            contact TEXT,
            image_url TEXT,
            status TEXT DEFAULT 'Available',
            created_at TEXT
        )
    """)

    conn.execute("""
        CREATE TABLE IF NOT EXISTS requests (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            listing_id INTEGER,
            requester_id INTEGER,
            owner_id INTEGER,
            message TEXT,
            request_type TEXT,
            status TEXT DEFAULT 'Pending',
            created_at TEXT
        )
    """)

    migrations = {
        "users": {
            "name": "TEXT",
            "username": "TEXT",
            "email": "TEXT",
            "password_hash": "TEXT",
            "salt": "TEXT",
            "created_at": "TEXT"
        },
        "listings": {
            "user_id": "INTEGER",
            "owner_id": "INTEGER",
            "title": "TEXT",
            "category": "TEXT",
            "description": "TEXT",
            "location": "TEXT",
            "price": "REAL",
            "listing_type": "TEXT",
            "contact": "TEXT",
            "image_url": "TEXT",
            "status": "TEXT DEFAULT 'Available'",
            "created_at": "TEXT"
        },
        "requests": {
            "listing_id": "INTEGER",
            "requester_id": "INTEGER",
            "owner_id": "INTEGER",
            "message": "TEXT",
            "request_type": "TEXT",
            "status": "TEXT DEFAULT 'Pending'",
            "created_at": "TEXT"
        }
    }

    for table, columns in migrations.items():
        for column, definition in columns.items():
            ensure_column(conn, table, column, definition)

    # Synchronize ownership in older listings.
    conn.execute("""
        UPDATE listings
        SET user_id = owner_id
        WHERE user_id IS NULL AND owner_id IS NOT NULL
    """)

    conn.execute("""
        UPDATE listings
        SET owner_id = user_id
        WHERE owner_id IS NULL AND user_id IS NOT NULL
    """)

    conn.commit()
    conn.close()


initialize_database()


# ==========================================================
# 4. PASSWORD SECURITY
# ==========================================================

def hash_password(password):
    salt = secrets.token_bytes(16)

    password_hash = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        salt,
        240000
    ).hex()

    return password_hash, salt.hex()


def verify_password(password, stored_hash, stored_salt):
    if not stored_hash or not stored_salt:
        return False

    try:
        salt = bytes.fromhex(stored_salt)

        calculated = hashlib.pbkdf2_hmac(
            "sha256",
            password.encode("utf-8"),
            salt,
            240000
        ).hex()

        if secrets.compare_digest(calculated, stored_hash):
            return True

    except (ValueError, TypeError):
        pass

    # Compatibility with older SHA-256 formats.
    try:
        old_hash_1 = hashlib.sha256(
            (stored_salt + password).encode()
        ).hexdigest()

        old_hash_2 = hashlib.sha256(
            (password + stored_salt).encode()
        ).hexdigest()

        return (
            secrets.compare_digest(old_hash_1, stored_hash)
            or secrets.compare_digest(old_hash_2, stored_hash)
        )

    except Exception:
        return False


# ==========================================================
# 5. REGISTRATION AND LOGIN
# ==========================================================

def register_user(name, username, email, password):
    conn = get_connection()

    try:
        existing = conn.execute("""
            SELECT id FROM users
            WHERE lower(username)=lower(?)
            OR lower(email)=lower(?)
        """, (username.strip(), email.strip())).fetchone()

        if existing:
            return False, "Username or email already exists."

        password_hash, salt = hash_password(password)

        conn.execute("""
            INSERT INTO users
            (name, username, email, password_hash, salt, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
        """, (
            name.strip(),
            username.strip(),
            email.strip().lower(),
            password_hash,
            salt,
            datetime.now().isoformat(timespec="seconds")
        ))

        conn.commit()
        return True, "Account created successfully."

    except sqlite3.IntegrityError:
        return False, "Username or email already exists."

    except sqlite3.Error as error:
        return False, f"Registration database error: {error}"

    finally:
        conn.close()


def login_user(identifier, password):
    conn = get_connection()

    try:
        user = conn.execute("""
            SELECT id, name, username, email, password_hash, salt
            FROM users
            WHERE lower(username)=lower(?)
            OR lower(email)=lower(?)
        """, (identifier.strip(), identifier.strip())).fetchone()

        if not user:
            return None

        user_id, name, username, email, stored_hash, salt = user

        if verify_password(password, stored_hash, salt):
            return {
                "id": user_id,
                "name": name,
                "username": username,
                "email": email
            }

        return None

    finally:
        conn.close()


# ==========================================================
# 6. SESSION STATE
# ==========================================================

for key, default in {
    "logged_in": False,
    "user": None,
    "dataset": None,
    "original_dataset": None,
    "cleaned_dataset": None,
    "processed_dataset": None
}.items():
    if key not in st.session_state:
        st.session_state[key] = default


# ==========================================================
# 7. LOGIN PAGE - FIXED HTML HEADING
# ==========================================================

def authentication_page():

    st.markdown(
        """
        <div style="
            text-align:center;
            padding:25px 5px;
            margin-bottom:15px;
        ">
            <h1 style="
                color:#FFFFFF;
                font-size:38px;
                font-weight:800;
                margin-bottom:8px;
            ">
                🧠 TOOL NEURAL NETWORK
            </h1>

            
        </div>
        """,
        unsafe_allow_html=True
    )

    left, center, right = st.columns([1, 1.5, 1])

    with center:
        login_tab, register_tab = st.tabs([
            "🔐 Login",
            "📝 Create Account"
        ])

        with login_tab:
            st.subheader("Welcome")
            st.write("Log in with your username or registered email.")

            identifier = st.text_input(
                "Username or Email",
                key="login_identifier"
            )

            password = st.text_input(
                "Password",
                type="password",
                key="login_password"
            )

            if st.button("Login", use_container_width=True):
                if not identifier or not password:
                    st.warning("Enter your username/email and password.")
                else:
                    user = login_user(identifier, password)

                    if user:
                        st.session_state.logged_in = True
                        st.session_state.user = user
                        st.rerun()
                    else:
                        st.error(
                            "Invalid username/email or password. "
                            "Check your registered details."
                        )

        with register_tab:
            st.subheader("Create Your Account")
            st.write("Register to use all project features.")

            name = st.text_input("Full Name", key="register_name")
            username = st.text_input("Username", key="register_username")
            email = st.text_input("Email Address", key="register_email")

            new_password = st.text_input(
                "Create Password",
                type="password",
                key="register_password"
            )

            confirm_password = st.text_input(
                "Confirm Password",
                type="password",
                key="register_confirm"
            )

            if st.button("Create Account", use_container_width=True):
                if not all([
                    name, username, email,
                    new_password, confirm_password
                ]):
                    st.warning("Please complete all fields.")

                elif "@" not in email or "." not in email:
                    st.warning("Enter a valid email address.")

                elif len(new_password) < 8:
                    st.warning("Password must contain at least 8 characters.")

                elif new_password != confirm_password:
                    st.error("Passwords do not match.")

                else:
                    success, message = register_user(
                        name, username, email, new_password
                    )

                    if success:
                        st.success(message + " You can now log in.")
                    else:
                        st.error(message)


# ==========================================================
# 8. CHART STYLING
# ==========================================================

def styled_chart(fig, height=430):
    fig.update_layout(
        template="plotly_dark",
        paper_bgcolor="#111827",
        plot_bgcolor="#111827",
        font=dict(color="#FFFFFF", size=14),
        title=dict(
            font=dict(color="#FFFFFF", size=21),
            x=0.02
        ),
        xaxis=dict(
            tickfont=dict(color="#FFFFFF"),
            title_font=dict(color="#FFFFFF"),
            gridcolor="#334155",
            automargin=True
        ),
        yaxis=dict(
            tickfont=dict(color="#FFFFFF"),
            title_font=dict(color="#FFFFFF"),
            gridcolor="#334155",
            automargin=True
        ),
        legend=dict(
            font=dict(color="#FFFFFF"),
            bgcolor="rgba(17,24,39,0.7)"
        ),
        height=height,
        margin=dict(l=60, r=35, t=70, b=85)
    )

    return fig


# ==========================================================
# 9. DASHBOARD
# ==========================================================

def dashboard_page():
    st.title("📊 Project Dashboard")
    st.caption("Intelligent Data Processing & Analytics")

    df = st.session_state.dataset

    if df is None:
        rows = columns = missing = duplicates = 0
    else:
        rows = len(df)
        columns = len(df.columns)
        missing = int(df.isnull().sum().sum())
        duplicates = int(df.duplicated().sum())

    a, b, c, d = st.columns(4)
    a.metric("Total Rows", rows)
    b.metric("Total Columns", columns)
    c.metric("Missing Values", missing)
    d.metric("Duplicate Rows", duplicates)

    st.divider()
    st.subheader("📈 Data Analytics Overview")

    if df is None:
        st.info("Upload a dataset to display dashboard graphs.")
        return

    left, right = st.columns(2)

    with left:
        missing_data = pd.DataFrame({
            "Column": df.columns,
            "Missing Values": df.isnull().sum().values
        })

        fig = px.bar(
            missing_data,
            x="Column",
            y="Missing Values",
            color="Missing Values",
            text="Missing Values",
            title="Missing Values by Column",
            color_continuous_scale="Viridis"
        )

        fig.update_traces(
            textposition="outside",
            textfont=dict(color="white")
        )

        fig.update_xaxes(tickangle=-35)

        st.plotly_chart(
            styled_chart(fig),
            use_container_width=True
        )

    with right:
        duplicate_count = int(df.duplicated().sum())
        unique_count = max(len(df) - duplicate_count, 0)

        quality = pd.DataFrame({
            "Category": ["Unique Rows", "Duplicate Rows"],
            "Count": [unique_count, duplicate_count]
        })

        fig = px.pie(
            quality,
            names="Category",
            values="Count",
            hole=0.55,
            title="Dataset Quality Distribution",
            color="Category",
            color_discrete_map={
                "Unique Rows": "#2563EB",
                "Duplicate Rows": "#F97316"
            }
        )

        fig.update_traces(
            textinfo="label+percent",
            textposition="inside",
            textfont=dict(color="white")
        )

        st.plotly_chart(
            styled_chart(fig),
            use_container_width=True
        )

    numeric = df.select_dtypes(include=np.number).columns.tolist()

    if numeric:
        st.divider()
        st.subheader("📊 Numeric Feature Distribution")

        selected = st.selectbox(
            "Choose a numeric column",
            numeric
        )

        fig = px.histogram(
            df,
            x=selected,
            nbins=30,
            marginal="box",
            title=f"Distribution of {selected}",
            color_discrete_sequence=["#6366F1"]
        )

        st.plotly_chart(
            styled_chart(fig, 470),
            use_container_width=True
        )

    if len(numeric) >= 2:
        st.subheader("🔥 Feature Correlation Heatmap")

        fig = px.imshow(
            df[numeric].corr(),
            text_auto=".2f",
            aspect="auto",
            color_continuous_scale="RdBu_r",
            title="Correlation Between Numeric Features"
        )

        st.plotly_chart(
            styled_chart(fig, 500),
            use_container_width=True
        )


# ==========================================================
# 10. DATASET UPLOAD
# ==========================================================

def upload_page():
    st.title("📂 Dataset Upload")
    st.write("Upload CSV, Excel or JSON datasets.")

    uploaded = st.file_uploader(
        "Choose your dataset",
        type=["csv", "xlsx", "xls", "json"],
        key="dataset_upload"
    )

    if uploaded:
        try:
            extension = Path(uploaded.name).suffix.lower()

            if extension == ".csv":
                df = pd.read_csv(uploaded)
            elif extension in [".xlsx", ".xls"]:
                df = pd.read_excel(uploaded)
            else:
                df = pd.read_json(uploaded)

            if df.empty:
                st.warning("Uploaded dataset is empty.")
                return

            st.session_state.dataset = df.copy()
            st.session_state.original_dataset = df.copy()
            st.session_state.cleaned_dataset = None
            st.session_state.processed_dataset = None

            st.success(f"{uploaded.name} uploaded successfully.")

        except Exception as error:
            st.error(f"Unable to read dataset: {error}")

    df = st.session_state.dataset

    if df is not None:
        st.subheader("Currently Loaded")

        st.dataframe(
            df.head(100),
            use_container_width=True
        )

        st.subheader("Dataset Information")

        info = pd.DataFrame({
            "Column": df.columns,
            "Data Type": df.dtypes.astype(str).values,
            "Missing Values": df.isnull().sum().values,
            "Unique Values": df.nunique().values
        })

        st.dataframe(info, use_container_width=True)

        st.download_button(
            "Download Dataset",
            data=df.to_csv(index=False).encode("utf-8"),
            file_name="uploaded_dataset.csv",
            mime="text/csv"
        )


# ==========================================================
# 11. DATA CLEANING
# ==========================================================

def cleaning_page():
    st.title("🧹 Data Cleaning")

    df = st.session_state.dataset

    if df is None:
        st.warning("Upload a dataset first.")
        return

    st.subheader("Original Dataset")
    st.dataframe(df.head(50), use_container_width=True)

    quality = pd.DataFrame({
        "Column": df.columns,
        "Missing Values": df.isnull().sum().values,
        "Missing Percentage": (
            df.isnull().mean().values * 100
        ).round(2),
        "Data Type": df.dtypes.astype(str).values
    })

    st.subheader("Data Quality Report")
    st.dataframe(quality, use_container_width=True)

    method = st.selectbox(
        "Missing Value Treatment",
        [
            "Do not change missing values",
            "Remove rows with missing values",
            "Fill numeric values with mean",
            "Fill numeric values with median",
            "Fill missing values with zero",
            "Fill missing values with mode"
        ]
    )

    remove_duplicates = st.checkbox(
        "Remove duplicate rows",
        value=True
    )

    if st.button("Run Data Cleaning"):
        cleaned = df.copy()

        if method == "Remove rows with missing values":
            cleaned = cleaned.dropna()

        elif method in [
            "Fill numeric values with mean",
            "Fill numeric values with median",
            "Fill missing values with zero"
        ]:
            for column in cleaned.select_dtypes(include=np.number).columns:
                if method == "Fill numeric values with mean":
                    value = cleaned[column].mean()
                elif method == "Fill numeric values with median":
                    value = cleaned[column].median()
                else:
                    value = 0

                if pd.notna(value):
                    cleaned[column] = cleaned[column].fillna(value)

        elif method == "Fill missing values with mode":
            for column in cleaned.columns:
                modes = cleaned[column].mode(dropna=True)
                if not modes.empty:
                    cleaned[column] = cleaned[column].fillna(
                        modes.iloc[0]
                    )

        if remove_duplicates:
            cleaned = cleaned.drop_duplicates()

        st.session_state.cleaned_dataset = cleaned.copy()
        st.session_state.dataset = cleaned.copy()

        st.success("Data cleaning completed successfully!")

    if st.session_state.cleaned_dataset is not None:
        cleaned = st.session_state.cleaned_dataset

        st.subheader("Cleaned Dataset")
        st.dataframe(cleaned.head(100), use_container_width=True)

        a, b, c = st.columns(3)
        a.metric("Rows After Cleaning", len(cleaned))
        b.metric("Missing Values", int(cleaned.isnull().sum().sum()))
        c.metric("Duplicate Rows", int(cleaned.duplicated().sum()))

        st.download_button(
            "Download Cleaned CSV",
            data=cleaned.to_csv(index=False).encode("utf-8"),
            file_name="cleaned_dataset.csv",
            mime="text/csv"
        )


# ==========================================================
# 12. DATA PREPROCESSING
# ==========================================================

def preprocessing_page():
    st.title("⚙️ Data Preprocessing")

    df = st.session_state.cleaned_dataset

    if df is None:
        df = st.session_state.dataset

    if df is None:
        st.warning("Upload a dataset first.")
        return

    numeric = df.select_dtypes(include=np.number).columns.tolist()
    categorical = df.select_dtypes(
        include=["object", "category", "bool"]
    ).columns.tolist()

    a, b = st.columns(2)
    a.metric("Numeric Columns", len(numeric))
    b.metric("Categorical Columns", len(categorical))

    scaling = st.selectbox(
        "Numeric Scaling",
        ["No Scaling", "Standard Scaling", "Min-Max Scaling"]
    )

    encoding = st.checkbox("Apply One-Hot Encoding", value=True)
    fill_missing = st.checkbox(
        "Fill missing values before preprocessing",
        value=True
    )

    if st.button("Start Preprocessing"):
        try:
            working = df.copy()

            if fill_missing:
                for column in working.columns:
                    if pd.api.types.is_numeric_dtype(working[column]):
                        value = working[column].median()
                        working[column] = working[column].fillna(
                            value if pd.notna(value) else 0
                        )
                    else:
                        modes = working[column].mode(dropna=True)
                        replacement = (
                            modes.iloc[0] if not modes.empty else "Unknown"
                        )
                        working[column] = working[column].fillna(replacement)

            numeric = working.select_dtypes(
                include=np.number
            ).columns.tolist()

            categorical = working.select_dtypes(
                include=["object", "category", "bool"]
            ).columns.tolist()

            transformers = []

            if numeric:
                numeric_steps = []

                if scaling == "Standard Scaling":
                    numeric_steps.append(("scaler", StandardScaler()))
                elif scaling == "Min-Max Scaling":
                    numeric_steps.append(("scaler", MinMaxScaler()))

                numeric_pipeline = (
                    Pipeline(numeric_steps)
                    if numeric_steps else "passthrough"
                )

                transformers.append((
                    "numeric",
                    numeric_pipeline,
                    numeric
                ))

            if categorical and encoding:
                try:
                    encoder = OneHotEncoder(
                        handle_unknown="ignore",
                        sparse_output=False
                    )
                except TypeError:
                    encoder = OneHotEncoder(
                        handle_unknown="ignore",
                        sparse=False
                    )

                transformers.append((
                    "categorical",
                    encoder,
                    categorical
                ))

            if transformers:
                transformer = ColumnTransformer(
                    transformers,
                    remainder="drop"
                )

                output = transformer.fit_transform(working)
                names = transformer.get_feature_names_out()

                result = pd.DataFrame(
                    output,
                    columns=names,
                    index=working.index
                )
            else:
                result = working.copy()

            st.session_state.processed_dataset = result.copy()
            st.success("Preprocessing completed successfully!")

        except Exception as error:
            st.error(f"Preprocessing error: {error}")

    if st.session_state.processed_dataset is not None:
        result = st.session_state.processed_dataset

        st.subheader("Preprocessed Dataset")
        st.dataframe(result.head(100), use_container_width=True)

        a, b = st.columns(2)
        a.metric("Processed Rows", result.shape[0])
        b.metric("Processed Features", result.shape[1])

        st.download_button(
            "Download Preprocessed Dataset",
            data=result.to_csv(index=False).encode("utf-8"),
            file_name="preprocessed_dataset.csv",
            mime="text/csv"
        )

    st.divider()
    st.subheader("Train/Test Split")

    target = st.selectbox(
        "Select Target Column",
        ["Select a target"] + df.columns.tolist()
    )

    test_size = st.slider(
        "Testing Data Percentage",
        10, 50, 20
    )

    if st.button("Create Train/Test Split"):
        if target == "Select a target":
            st.warning("Select a target column.")
        else:
            try:
                split_df = df.dropna(subset=[target])

                X = split_df.drop(columns=[target])
                y = split_df[target]

                if len(split_df) < 2:
                    st.error("At least two rows are required.")
                else:
                    X_train, X_test, y_train, y_test = train_test_split(
                        X,
                        y,
                        test_size=test_size / 100,
                        random_state=42
                    )

                    st.success("Train/Test split created.")

                    a, b = st.columns(2)
                    a.metric("Training Rows", len(X_train))
                    b.metric("Testing Rows", len(X_test))

                    st.write("Training Features")
                    st.dataframe(X_train.head(), use_container_width=True)

                    st.write("Testing Features")
                    st.dataframe(X_test.head(), use_container_width=True)

            except Exception as error:
                st.error(f"Train/Test split error: {error}")


# ==========================================================
# 13. DOCUMENT PROCESSING
# ==========================================================

def extract_document_text(uploaded):
    extension = Path(uploaded.name).suffix.lower()

    if extension in [".txt", ".md"]:
        return uploaded.getvalue().decode(
            "utf-8",
            errors="replace"
        )

    if extension == ".pdf":
        if PdfReader is None:
            raise ImportError("Install pypdf.")

        reader = PdfReader(uploaded)

        return "\n".join(
            page.extract_text() or ""
            for page in reader.pages
        )

    if extension == ".docx":
        if Document is None:
            raise ImportError("Install python-docx.")

        document = Document(uploaded)

        return "\n".join(
            paragraph.text
            for paragraph in document.paragraphs
        )

    if extension == ".pptx":
        if Presentation is None:
            raise ImportError("Install python-pptx.")

        presentation = Presentation(uploaded)
        texts = []

        for slide in presentation.slides:
            for shape in slide.shapes:
                if hasattr(shape, "text"):
                    texts.append(shape.text)

        return "\n".join(texts)

    raise ValueError("Unsupported document format.")


def documents_page():
    st.title("📄 Document Processing")

    st.write(
        "Extract text from PDF, Word, PowerPoint, TXT and Markdown."
    )

    uploaded = st.file_uploader(
        "Upload Document",
        type=["pdf", "docx", "pptx", "txt", "md"],
        key="document_upload"
    )

    if uploaded:
        try:
            text = extract_document_text(uploaded)

            st.success("Text extracted successfully!")

            st.text_area(
                "Extracted Text",
                text,
                height=350
            )

            a, b = st.columns(2)
            a.metric("Characters", len(text))
            b.metric("Words", len(text.split()))

            st.download_button(
                "Download Extracted Text",
                data=text.encode("utf-8"),
                file_name="extracted_text.txt",
                mime="text/plain"
            )

        except Exception as error:
            st.error(f"Document processing error: {error}")

    st.info(
        "Scanned PDF OCR is not included in this version."
    )


# ==========================================================
# 14. EQUIPMENT MARKETPLACE
# ==========================================================

def marketplace_page():
    st.title("🛒 Equipment Marketplace")

    st.write(
        "Discover equipment available for buying and renting."
    )

    search_text = st.text_input(
        "Search equipment or location",
        placeholder="Search laptop, camera, Ratnagiri..."
    )

    a, b = st.columns(2)

    with a:
        category = st.selectbox(
            "Category",
            [
                "All", "Laptop", "Camera", "Electronics",
                "Lab Equipment", "Tools", "Other"
            ]
        )

    with b:
        listing_type = st.selectbox(
            "Listing Type",
            ["All", "Buy", "Rent"]
        )

    conn = get_connection()

    query = """
        SELECT
            l.id,
            l.title,
            l.category,
            l.description,
            l.location,
            l.price,
            l.listing_type,
            l.contact,
            l.image_url,
            COALESCE(l.owner_id, l.user_id),
            u.name
        FROM listings l
        LEFT JOIN users u
        ON u.id = COALESCE(l.owner_id, l.user_id)
        WHERE l.status = 'Available'
    """

    params = []

    if search_text:
        query += """
            AND (
                lower(l.title) LIKE ?
                OR lower(l.description) LIKE ?
                OR lower(l.location) LIKE ?
            )
        """

        term = f"%{search_text.lower()}%"
        params.extend([term, term, term])

    if category != "All":
        query += " AND l.category = ?"
        params.append(category)

    if listing_type != "All":
        query += " AND l.listing_type = ?"
        params.append(listing_type)

    query += " ORDER BY l.id DESC"

    listings = conn.execute(query, params).fetchall()
    conn.close()

    if not listings:
        st.info("No matching equipment listings found.")

    for item in listings:
        (
            listing_id,
            title,
            item_category,
            description,
            location,
            price,
            item_type,
            contact,
            image_path,
            owner_id,
            owner_name
        ) = item

        with st.container(border=True):
            left, right = st.columns([1, 2])

            with left:
                if image_path:
                    path = Path(image_path)

                    if not path.is_absolute():
                        path = BASE_DIR / path

                    if path.exists():
                        st.image(
                            str(path),
                            use_container_width=True
                        )
                    else:
                        st.write("📦 Equipment photo unavailable")
                else:
                    st.write("📦 No photo uploaded")

            with right:
                st.subheader(title)

                st.caption(
                    f"{item_category} | {item_type} | {location}"
                )

                st.write(description)
                st.markdown(f"### ₹{price:,.2f}")
                st.write(
                    f"Seller: {owner_name or 'Marketplace Member'}"
                )

                if owner_id == st.session_state.user["id"]:
                    st.info("This is your listing.")
                else:
                    with st.expander("Send Enquiry"):
                        message = st.text_area(
                            "Message to owner",
                            key=f"message_{listing_id}"
                        )

                        if st.button(
                            "Send Request",
                            key=f"request_{listing_id}"
                        ):
                            conn = get_connection()

                            try:
                                conn.execute("""
                                    INSERT INTO requests
                                    (
                                        listing_id,
                                        requester_id,
                                        owner_id,
                                        message,
                                        request_type,
                                        status,
                                        created_at
                                    )
                                    VALUES (?, ?, ?, ?, ?, ?, ?)
                                """, (
                                    listing_id,
                                    st.session_state.user["id"],
                                    owner_id,
                                    message,
                                    item_type,
                                    "Pending",
                                    datetime.now().isoformat(
                                        timespec="seconds"
                                    )
                                ))

                                conn.commit()
                                st.success("Request sent successfully!")
                                st.rerun()

                            except sqlite3.Error as error:
                                st.error(f"Request error: {error}")

                            finally:
                                conn.close()


# ==========================================================
# 15. ADD EQUIPMENT WITH PHOTO UPLOAD
# ==========================================================

def add_listing_page():
    st.title("➕ Add Equipment")

    st.write(
        "Publish your equipment for buying or renting."
    )

    st.markdown("""
    <div style="
        background:linear-gradient(90deg,#172554,#312E81);
        padding:20px;
        border-radius:12px;
        margin-bottom:20px;
    ">
        <h2 style="color:white;margin:0;">
            📦 Create Your Equipment Listing
        </h2>
        <p style="color:#E2E8F0;margin-top:8px;">
            Add product details, upload a photo and publish your listing.
        </p>
    </div>
    """, unsafe_allow_html=True)

    st.subheader("📸 Upload Equipment Photo")

    uploaded_image = st.file_uploader(
        "Choose an image from your laptop",
        type=["png", "jpg", "jpeg", "webp"],
        help="Upload a clear photo of your equipment.",
        key="equipment_photo"
    )

    if uploaded_image is not None:
        st.success("Photo selected successfully!")

        st.image(
            uploaded_image,
            caption="Equipment photo preview",
            width=300
        )

    st.divider()

    with st.form("add_listing_form"):
        st.subheader("📝 Equipment Information")

        title = st.text_input(
            "Equipment Name",
            placeholder="Example: Dell Laptop"
        )

        category = st.selectbox(
            "Equipment Category",
            [
                "Laptop",
                "Camera",
                "Electronics",
                "Lab Equipment",
                "Tools",
                "Other"
            ]
        )

        listing_type = st.selectbox(
            "Listing Type",
            ["Buy", "Rent"]
        )

        price = st.number_input(
            "Price / Rental Amount (₹)",
            min_value=0.0,
            step=100.0,
            value=0.0
        )

        location = st.text_input(
            "Location / City",
            placeholder="Example: Ratnagiri"
        )

        description = st.text_area(
            "Description",
            placeholder="Describe equipment condition and features..."
        )

        contact = st.text_input(
            "Contact Number",
            placeholder="Enter your contact number"
        )

        submitted = st.form_submit_button(
            "🚀 PUBLISH LISTING",
            use_container_width=True
        )

    if not submitted:
        return

    if not title.strip():
        st.error("Please enter equipment name.")
        return

    if not location.strip():
        st.error("Please enter location.")
        return

    if not description.strip():
        st.error("Please enter equipment description.")
        return

    if price <= 0:
        st.error("Enter a price greater than zero.")
        return

    saved_image_path = None

    try:
        if uploaded_image is not None:
            extension = Path(uploaded_image.name).suffix.lower()

            if extension not in [".png", ".jpg", ".jpeg", ".webp"]:
                st.error("Unsupported image format.")
                return

            image_name = str(uuid.uuid4()) + extension
            image_path = UPLOAD_DIR / image_name

            with open(image_path, "wb") as image_file:
                image_file.write(uploaded_image.getvalue())

            saved_image_path = str(
                image_path.relative_to(BASE_DIR)
            )

        user_id = st.session_state.user["id"]
        conn = get_connection()

        # Both owner_id and user_id are populated.
        # This helps with older database schemas.
        columns = table_columns(conn, "listings")

        listing_values = {
            "user_id": user_id,
            "owner_id": user_id,
            "title": title.strip(),
            "category": category,
            "description": description.strip(),
            "location": location.strip(),
            "price": price,
            "listing_type": listing_type,
            "contact": contact.strip(),
            "image_url": saved_image_path,
            "status": "Available",
            "created_at": datetime.now().isoformat(
                timespec="seconds"
            )
        }

        insert_columns = [
            column for column in listing_values
            if column in columns
        ]

        placeholders = ", ".join(
            ["?"] * len(insert_columns)
        )

        column_sql = ", ".join(
            f'"{column}"' for column in insert_columns
        )

        values = [
            listing_values[column]
            for column in insert_columns
        ]

        conn.execute(
            f"""
            INSERT INTO listings ({column_sql})
            VALUES ({placeholders})
            """,
            values
        )

        conn.commit()
        conn.close()

        st.success(
            "🎉 Your equipment listing has been published successfully!"
        )

        st.balloons()

    except Exception as error:
        st.error(f"Unable to publish listing: {error}")


# ==========================================================
# 16. MY LISTINGS
# ==========================================================

def my_listings_page():
    st.title("📦 My Listings")

    user_id = st.session_state.user["id"]
    conn = get_connection()

    rows = conn.execute("""
        SELECT
            id,
            title,
            category,
            location,
            price,
            listing_type,
            status,
            image_url
        FROM listings
        WHERE COALESCE(owner_id, user_id) = ?
        ORDER BY id DESC
    """, (user_id,)).fetchall()

    conn.close()

    if not rows:
        st.info("You have not published any listings.")
        return

    for row in rows:
        (
            listing_id,
            title,
            category,
            location,
            price,
            kind,
            status,
            image_path
        ) = row

        with st.container(border=True):
            left, right = st.columns([1, 2])

            with left:
                if image_path:
                    path = Path(image_path)

                    if not path.is_absolute():
                        path = BASE_DIR / path

                    if path.exists():
                        st.image(
                            str(path),
                            use_container_width=True
                        )
                    else:
                        st.write("📦 Photo unavailable")
                else:
                    st.write("📦 No photo")

            with right:
                st.subheader(title)
                st.write(f"{category} | {kind} | {location}")
                st.write(f"Price: ₹{price:,.2f}")
                st.write(f"Status: {status}")

                if status == "Available":
                    if st.button(
                        "Mark as Unavailable",
                        key=f"unavailable_{listing_id}"
                    ):
                        conn = get_connection()

                        conn.execute("""
                            UPDATE listings
                            SET status='Unavailable'
                            WHERE id=?
                            AND COALESCE(owner_id, user_id)=?
                        """, (listing_id, user_id))

                        conn.commit()
                        conn.close()

                        st.success("Listing updated.")
                        st.rerun()


# ==========================================================
# 17. REQUESTS AND ENQUIRIES
# ==========================================================

def requests_page():
    st.title("📬 Requests & Enquiries")

    user_id = st.session_state.user["id"]
    conn = get_connection()

    received = conn.execute("""
        SELECT
            r.id,
            r.message,
            r.request_type,
            r.status,
            u.name,
            l.title
        FROM requests r
        LEFT JOIN users u ON r.requester_id = u.id
        LEFT JOIN listings l ON r.listing_id = l.id
        WHERE r.owner_id = ?
        ORDER BY r.id DESC
    """, (user_id,)).fetchall()

    sent = conn.execute("""
        SELECT
            r.id,
            r.message,
            r.request_type,
            r.status,
            l.title
        FROM requests r
        LEFT JOIN listings l ON r.listing_id = l.id
        WHERE r.requester_id = ?
        ORDER BY r.id DESC
    """, (user_id,)).fetchall()

    conn.close()

    received_tab, sent_tab = st.tabs([
        "Received Requests",
        "My Sent Requests"
    ])

    with received_tab:
        if not received:
            st.info("No requests received yet.")

        for row in received:
            (
                request_id,
                message,
                kind,
                status,
                requester,
                title
            ) = row

            with st.container(border=True):
                st.subheader(title or "Equipment")
                st.write(f"From: {requester or 'Member'}")
                st.write(f"Request type: {kind}")
                st.write(f"Message: {message or 'No message'}")
                st.write(f"Status: {status}")

                if status == "Pending":
                    a, b = st.columns(2)

                    if a.button(
                        "Accept",
                        key=f"accept_{request_id}"
                    ):
                        conn = get_connection()

                        conn.execute("""
                            UPDATE requests
                            SET status='Accepted'
                            WHERE id=? AND owner_id=?
                        """, (request_id, user_id))

                        conn.commit()
                        conn.close()
                        st.rerun()

                    if b.button(
                        "Reject",
                        key=f"reject_{request_id}"
                    ):
                        conn = get_connection()

                        conn.execute("""
                            UPDATE requests
                            SET status='Rejected'
                            WHERE id=? AND owner_id=?
                        """, (request_id, user_id))

                        conn.commit()
                        conn.close()
                        st.rerun()

    with sent_tab:
        if not sent:
            st.info("You have not sent any requests.")

        for row in sent:
            (
                request_id,
                message,
                kind,
                status,
                title
            ) = row

            with st.container(border=True):
                st.subheader(title or "Equipment")
                st.write(f"Request type: {kind}")
                st.write(f"Message: {message or 'No message'}")
                st.write(f"Status: {status}")


# ==========================================================
# 18. MY ACCOUNT
# ==========================================================

def account_page():
    st.title("👤 My Account")

    user = st.session_state.user

    st.write(f"**Full Name:** {user['name']}")
    st.write(f"**Username:** {user['username']}")
    st.write(f"**Email:** {user['email']}")

    st.divider()
    st.subheader("Change Password")

    old_password = st.text_input(
        "Current Password",
        type="password",
        key="old_password"
    )

    new_password = st.text_input(
        "New Password",
        type="password",
        key="new_password"
    )

    confirm_password = st.text_input(
        "Confirm New Password",
        type="password",
        key="confirm_password"
    )

    if st.button("Update Password"):
        if not old_password or not new_password or not confirm_password:
            st.warning("Complete all password fields.")

        elif len(new_password) < 8:
            st.warning("Password must contain at least 8 characters.")

        elif new_password != confirm_password:
            st.error("New passwords do not match.")

        else:
            conn = get_connection()

            row = conn.execute("""
                SELECT password_hash, salt
                FROM users
                WHERE id=?
            """, (user["id"],)).fetchone()

            if row and verify_password(old_password, row[0], row[1]):
                new_hash, new_salt = hash_password(new_password)

                conn.execute("""
                    UPDATE users
                    SET password_hash=?, salt=?
                    WHERE id=?
                """, (new_hash, new_salt, user["id"]))

                conn.commit()
                st.success("Password updated successfully.")
            else:
                st.error("Current password is incorrect.")

            conn.close()


# ==========================================================
# 19. MAIN APPLICATION
# ==========================================================

def main():

    if not st.session_state.logged_in:
        authentication_page()
        return

    user = st.session_state.user

    with st.sidebar:

        st.markdown("""
        <div style="
            color:white;
            font-size:25px;
            font-weight:800;
            line-height:1.3;
            padding:8px 0;
        ">
            🧠 TOOL NEURAL NETWORK
        </div>
        """, unsafe_allow_html=True)

        st.caption("AI & DATA PROCESSING PLATFORM")
        st.divider()

        st.write(f"Welcome, **{user['name']}**")

        page = st.radio(
            "Navigation",
            [
                "Dashboard",
                "Dataset Upload",
                "Data Cleaning",
                "Data Preprocessing",
                "Document Processing",
                "Equipment Marketplace",
                "Add Equipment",
                "My Listings",
                "Requests & Enquiries",
                "My Account"
            ]
        )

        st.divider()

        if st.button("🚪 Logout", use_container_width=True):
            for key in [
                "logged_in",
                "user",
                "dataset",
                "original_dataset",
                "cleaned_dataset",
                "processed_dataset"
            ]:
                st.session_state.pop(key, None)

            st.rerun()

    if page == "Dashboard":
        dashboard_page()

    elif page == "Dataset Upload":
        upload_page()

    elif page == "Data Cleaning":
        cleaning_page()

    elif page == "Data Preprocessing":
        preprocessing_page()

    elif page == "Document Processing":
        documents_page()

    elif page == "Equipment Marketplace":
        marketplace_page()

    elif page == "Add Equipment":
        add_listing_page()

    elif page == "My Listings":
        my_listings_page()

    elif page == "Requests & Enquiries":
        requests_page()

    elif page == "My Account":
        account_page()


if __name__ == "__main__":
    main()
