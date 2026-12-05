import random


# Function to generate a user-specific password
def user_specific_password(name, work_number):
    # Combine the name and work number
    base_characters = (name + str(work_number)).replace(" ", "").replace("a", "")
    # Shuffle the characters to create a unique password
    random.seed(base_characters)  # Ensures the password is consistent for the same input
    password = ''.join(random.sample(base_characters, min(len(base_characters), 8)))
    return password


# Dictionary to store registered users
user_database = {}


def register_user():
    """Register a new user and generate their password."""
    name = input("Enter your name: ")
    work_number = input("Enter your work number: ")

    if name in user_database:
        print("User already registered.")
    else:
        password = user_specific_password(name, work_number)
        user_database[name] = {"work_number": work_number, "password": password}
        print(f"Registration successful! Your password is: {password}")


def login_user():
    """Log in an existing user and display their password."""
    name = input("Enter your name: ")
    work_number = input("Enter your work number: ")

    if name in user_database and user_database[name]["work_number"] == work_number:
        print(f"Login successful! Your password is: {user_database[name]['password']}")
    else:
        print("Invalid name or work number. Please try again.")


# Main program
if __name__ == "__main__":
    while True:
        print("\n1. Register")
        print("2. Login")
        print("3. Exit")
        choice = input("Enter your choice: ")

        if choice == "1":
            register_user()
        elif choice == "2":
            login_user()
        elif choice == "3":
            print("Exiting the program. Goodbye!")
            break
        else:
            print("Invalid choice. Please try again.")
