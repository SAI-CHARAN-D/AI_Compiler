"""Dataset module for loading and serving evaluation prompts and ground truth configs."""

TEST_DATASET = [
    # --- NORMAL CATEGORY (6 prompts, different domains) ---
    {
        "category": "normal",
        "prompt": "Build a Customer Relationship Management (CRM) system where sales agents can create customer profiles, track communication notes, and manage deals through a sales pipeline with stages (Lead, Proposal, Won, Lost)."
    },
    {
        "category": "normal",
        "prompt": "An online library management system where librarians can catalog books with title, author, and ISBN, and registered members can search, borrow, and return books. The system tracks borrow dates and return due dates."
    },
    {
        "category": "normal",
        "prompt": "A doctor appointment scheduling application. Patients can register and book slots with doctors. Doctors can define their weekly availability schedules. The system prevents booking overlaps."
    },
    {
        "category": "normal",
        "prompt": "A recipe sharing platform where cooks can post recipes with ingredients, steps, and cooking times. General users can view recipes. Administrators review and approve recipes before they are made public."
    },
    {
        "category": "normal",
        "prompt": "A collaborative task manager. Users can create projects, add tasks with due dates and priority tags (High, Medium, Low), and assign them to team members. Project managers can mark projects as completed."
    },
    {
        "category": "normal",
        "prompt": "An inventory tracking system. Warehouse workers can log incoming products, record suppliers, and track stock levels. The system records stock movements (inflow, outflow) and alerts managers when stock falls below 10 units."
    },

    # --- VAGUE CATEGORY (4 prompts) ---
    {
        "category": "vague",
        "prompt": "Make an app to do stuff online with files and stuff."
    },
    {
        "category": "vague",
        "prompt": "A system for managing things in my company."
    },
    {
        "category": "vague",
        "prompt": "I need a platform where people can connect and share information."
    },
    {
        "category": "vague",
        "prompt": "A business tool for tracking daily work operations."
    },

    # --- CONFLICTING CATEGORY (3 prompts) ---
    {
        "category": "conflicting",
        "prompt": "A library book borrowing app. Users can borrow any number of books at any time. However, the system must strictly limit each user to a maximum of 3 active book borrowings at a time."
    },
    {
        "category": "conflicting",
        "prompt": "An appointment booking system where customers can schedule slots freely 24/7. However, bookings are only permitted during standard business hours (9 AM to 5 PM)."
    },
    {
        "category": "conflicting",
        "prompt": "An expense tracker where employees can submit expenses without approval for instant reimbursement. However, all expense submissions must be reviewed and approved by a Manager before any money is paid out."
    },

    # --- INCOMPLETE CATEGORY (3 prompts) ---
    {
        "category": "incomplete",
        "prompt": "A school grading application where teachers can enter student grades."
    },
    {
        "category": "incomplete",
        "prompt": "An online marketplace where buyers can purchase items."
    },
    {
        "category": "incomplete",
        "prompt": "A gym member check-in app where members can log their attendance."
    }
]
