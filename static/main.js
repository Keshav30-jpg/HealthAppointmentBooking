// =============================
// Profile Dropdown
// =============================
document.addEventListener("DOMContentLoaded", () => {
  const profileImg = document.querySelector(".navbar .profile-dropdown img");
  const profileMenu = document.querySelector(".profile-menu");

  if (profileImg && profileMenu) {
    profileImg.addEventListener("click", () => {
      profileMenu.style.display =
        profileMenu.style.display === "block" ? "none" : "block";
    });

    document.addEventListener("click", (e) => {
      if (!profileMenu.contains(e.target) && e.target !== profileImg) {
        profileMenu.style.display = "none";
      }
    });
  }
});

// =============================
// Dark/Light Mode Toggle
// =============================
function toggleDarkMode() {
  document.body.classList.toggle("dark-mode");
  const mode = document.body.classList.contains("dark-mode")
    ? "dark"
    : "light";
  localStorage.setItem("theme", mode);
}

window.onload = () => {
  const savedTheme = localStorage.getItem("theme");
  if (savedTheme === "dark") {
    document.body.classList.add("dark-mode");
  }
};

// =============================
// Toast Notification
// =============================
function showToast(message, type = "success") {
  const toast = document.createElement("div");
  toast.classList.add("toast");
  toast.style.background =
    type === "error" ? "#e74a3b" : "#1cc88a";
  toast.textContent = message;
  document.body.appendChild(toast);
  toast.style.display = "block";

  setTimeout(() => {
    toast.remove();
  }, 3000);
}

// Example usage:
// showToast("Appointment booked successfully!");

