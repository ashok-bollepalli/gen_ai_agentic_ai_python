"""Streamlit UI for the Student Management app."""
import streamlit as st
from mysql.connector import IntegrityError, Error
import backend

st.set_page_config(page_title="Student Management", page_icon="🎓", layout="wide")

@st.cache_resource
def initialize_database():
    backend.init_db()

try:
    initialize_database()
except Exception as exc:
    st.error(f"Database is not ready: {exc}")
    st.info("Check that the MySQL container is healthy, then refresh this page.")
    st.stop()

st.title("🎓 Student Management")
st.caption("Python • Streamlit • MySQL • Docker Compose")

with st.sidebar:
    st.header("Add a student")
    with st.form("add_student_form", clear_on_submit=True):
        name = st.text_input("Full name")
        email = st.text_input("Email")
        course = st.text_input("Course")
        phone = st.text_input("Phone (optional)")
        submitted = st.form_submit_button("Add student", use_container_width=True)
        if submitted:
            if not name.strip() or not email.strip() or not course.strip():
                st.warning("Name, email and course are required.")
            else:
                try:
                    backend.add_student(name, email, course, phone)
                    st.success("Student added successfully.")
                    st.rerun()
                except IntegrityError:
                    st.error("That email address is already registered.")
                except Error as exc:
                    st.error(f"Could not save student: {exc}")

st.subheader("Student directory")
search = st.text_input("Search by name, email or course", placeholder="Type to filter students…")
try:
    students = backend.list_students(search)
except Error as exc:
    st.error(f"Could not load students: {exc}")
    st.stop()

m1, m2 = st.columns(2)
m1.metric("Students shown", len(students))
m2.metric("Courses represented", len({s["course"] for s in students}))

if students:
    st.dataframe(
        [{"ID": s["id"], "Name": s["name"], "Email": s["email"],
          "Course": s["course"], "Phone": s["phone"] or "—",
          "Created": str(s["created_at"])} for s in students],
        use_container_width=True, hide_index=True
    )
else:
    st.info("No students found. Add a student using the form in the sidebar.")

st.divider()
st.subheader("Update or delete a student")
if students:
    options = {f'{s["id"]} — {s["name"]} ({s["email"]})': s for s in students}
    selected_label = st.selectbox("Select student", list(options))
    selected = options[selected_label]
    left, right = st.columns(2)

    with left:
        with st.form("update_student_form"):
            edit_name = st.text_input("Name", value=selected["name"])
            edit_email = st.text_input("Email", value=selected["email"])
            edit_course = st.text_input("Course", value=selected["course"])
            edit_phone = st.text_input("Phone", value=selected["phone"] or "")
            update_clicked = st.form_submit_button("Update student")
            if update_clicked:
                if not edit_name.strip() or not edit_email.strip() or not edit_course.strip():
                    st.warning("Name, email and course are required.")
                else:
                    try:
                        backend.update_student(selected["id"], edit_name, edit_email, edit_course, edit_phone)
                        st.success("Student updated.")
                        st.rerun()
                    except IntegrityError:
                        st.error("Another student already uses that email.")
                    except Error as exc:
                        st.error(f"Update failed: {exc}")

    with right:
        st.warning(f'Delete **{selected["name"]}**? This cannot be undone.')
        if st.button("Delete selected student", type="primary"):
            try:
                backend.delete_student(selected["id"])
                st.success("Student deleted.")
                st.rerun()
            except Error as exc:
                st.error(f"Delete failed: {exc}")
else:
    st.caption("Add a student to enable editing and deletion.")
