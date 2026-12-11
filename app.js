
// =====================================
// COMMON FUNCTIONS
// =====================================

const $ = (id) => document.getElementById(id);


async function postJSON(url, data) {
    const response = await fetch(url, {
        method: "POST",
        headers: {
            "Content-Type": "application/json"
        },
        body: JSON.stringify(data)
    });

    const result = await response.json();

    if (!response.ok || !result.success) {
        throw new Error(
            result.error || "Something went wrong."
        );
    }

    return result;
}


// =====================================
// LOGIN / REGISTER FORM SWITCHING
// =====================================

if ($("showRegister")) {
    $("showRegister").addEventListener("click", function(event) {
        event.preventDefault();

        $("loginForm").classList.add("hidden");
        $("registerForm").classList.remove("hidden");
        $("loginMessage").textContent = "";
    });
}

if ($("showLogin")) {
    $("showLogin").addEventListener("click", function(event) {
        event.preventDefault();

        $("registerForm").classList.add("hidden");
        $("loginForm").classList.remove("hidden");
        $("loginMessage").textContent = "";
    });
}


// =====================================
// EMAIL LOGIN
// =====================================

if ($("loginForm")) {
    $("loginForm").addEventListener("submit", async function(event) {
        event.preventDefault();

        const email = $("loginEmail").value.trim();
        const password = $("loginPassword").value;

        const button = $("loginButton");
        const message = $("loginMessage");

        button.disabled = true;
        message.textContent = "Checking your account...";

        try {
            const result = await postJSON("/api/login", {
                email: email,
                password: password
            });

            message.textContent = "Login successful.";

            window.location.href = result.redirect;

        } catch (error) {
            message.textContent = error.message;

        } finally {
            button.disabled = false;
        }
    });
}


// =====================================
// EMAIL REGISTRATION
// =====================================

if ($("registerForm")) {
    $("registerForm").addEventListener("submit", async function(event) {
        event.preventDefault();

        const name = $("registerName").value.trim();
        const email = $("registerEmail").value.trim();
        const password = $("registerPassword").value;
        const confirmPassword = $("confirmPassword").value;

        const button = $("registerButton");
        const message = $("loginMessage");

        if (password.length < 8) {
            message.textContent =
                "Password must contain at least 8 characters.";
            return;
        }

        if (password !== confirmPassword) {
            message.textContent =
                "Passwords do not match.";
            return;
        }

        button.disabled = true;
        message.textContent = "Creating your account...";

        try {
            const result = await postJSON("/api/register", {
                name: name,
                email: email,
                password: password
            });

            message.textContent = "Account created successfully.";

            window.location.href = result.redirect;

        } catch (error) {
            message.textContent = error.message;

        } finally {
            button.disabled = false;
        }
    });
}


// =====================================
// SAFE HTML DISPLAY
// =====================================

function escapeHTML(value) {
    return String(value ?? "").replace(
        /[&<>"']/g,
        character => ({
            "&": "&amp;",
            "<": "&lt;",
            ">": "&gt;",
            '"': "&quot;",
            "'": "&#39;"
        })[character]
    );
}


// =====================================
// COMPLAINT TRACKING
// =====================================

if ($("trackBtn")) {
    $("trackBtn").addEventListener("click", async function() {

        const complaintID = $("trackId").value.trim();
        const resultBox = $("trackResult");

        if (!complaintID) {
            resultBox.textContent = "Enter your complaint ID.";
            return;
        }

        resultBox.textContent = "Checking complaint...";

        try {
            const response = await fetch(
                "/track?id=" + encodeURIComponent(complaintID)
            );

            const result = await response.json();

            if (!response.ok || !result.success) {
                throw new Error(
                    result.error || "Complaint not found."
                );
            }

            const c = result.complaint;

            resultBox.innerHTML = `
                <div class="track-card">

                    <h3>
                        ${escapeHTML(c.complaint_code)}
                    </h3>

                    <span class="status">
                        ${escapeHTML(c.status)}
                    </span>

                    <p>
                        <b>Category:</b>
                        ${escapeHTML(c.category)}
                    </p>

                    <p>
                        ${escapeHTML(c.description)}
                    </p>

                    <p>
                        <small>
                            Submitted: ${escapeHTML(c.created_at)}
                        </small>
                    </p>

                    <p>
                        <small>
                            Updated: ${escapeHTML(c.updated_at)}
                        </small>
                    </p>

                    ${
                        c.admin_note
                        ? `<p><b>Admin update:</b>
                           ${escapeHTML(c.admin_note)}</p>`
                        : ""
                    }

                    ${
                        c.photo_url
                        ? `<p>
                            <a href="${escapeHTML(c.photo_url)}" target="_blank">
                                View Uploaded Photo
                            </a>
                           </p>`
                        : ""
                    }

                </div>
            `;

        } catch (error) {
            resultBox.textContent = error.message;
        }
    });
}


// =====================================
// ADMIN CHARTS
// =====================================

if (window.ADMIN_CHART && window.Chart) {

    const data = window.ADMIN_CHART;

    const statusCanvas = $("statusChart");
    const categoryCanvas = $("categoryChart");

    if (statusCanvas) {
        new Chart(statusCanvas, {
            type: "bar",

            data: {
                labels: data.statusLabels,

                datasets: [{
                    label: "Complaints",
                    data: data.statusValues,

                    backgroundColor: [
                        "#a8c69f",
                        "#719b78",
                        "#3e7655",
                        "#b9a38c"
                    ],

                    borderRadius: 8
                }]
            },

            options: {
                responsive: true,

                plugins: {
                    legend: {
                        display: false
                    }
                },

                scales: {
                    y: {
                        beginAtZero: true,
                        ticks: {
                            precision: 0
                        }
                    }
                }
            }
        });
    }

    if (categoryCanvas) {
        new Chart(categoryCanvas, {
            type: "doughnut",

            data: {
                labels: data.categoryLabels,

                datasets: [{
                    data: data.categoryValues,

                    backgroundColor: [
                        "#315d43",
                        "#6f9875",
                        "#a6c49a",
                        "#d2dfc7",
                        "#c4a982",
                        "#8eaa9a"
                    ]
                }]
            },

            options: {
                responsive: true,

                plugins: {
                    legend: {
                        position: "bottom"
                    }
                }
            }
        });
    }
}
