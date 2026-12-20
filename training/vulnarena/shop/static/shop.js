"use strict";
const panel = document.querySelector("#panel");
const body = document.querySelector("#panel-body");
const notice = document.querySelector("#notice");
const money = (cents) =>
  new Intl.NumberFormat("en-US", { style: "currency", currency: "USD" }).format(
    cents / 100,
  );
let profile = null;
let checkoutKey = null;
function el(tag, text) {
  const node = document.createElement(tag);
  if (text !== undefined) node.textContent = text;
  return node;
}
function message(error) {
  if (panel.open) {
    let target = body.querySelector(".message");
    if (!target) {
      target = el("p");
      target.className = "message";
      target.setAttribute("role", "status");
      body.prepend(target);
    }
    target.textContent = error.message;
  } else notice.textContent = error.message;
}
async function api(path, method = "GET", payload) {
  const options = { method };
  if (method !== "GET") {
    options.headers = {
      "Content-Type": "application/json",
      "X-VulnArena-Request": "shop",
    };
    options.body = JSON.stringify(payload || {});
  }
  const res = await fetch("/api" + path, options);
  const result = await res.json();
  if (!res.ok) throw new Error(result.error || "Request failed.");
  return result;
}
function button(label, action) {
  const node = el("button", label);
  node.type = "button";
  node.addEventListener("click", async () => {
    node.disabled = true;
    try {
      await action();
    } catch (error) {
      message(error);
    } finally {
      node.disabled = false;
    }
  });
  return node;
}
function form(title, fields, submit, handler) {
  const node = el("form");
  node.append(el("h3", title));
  for (const [key, label, type, value] of fields) {
    const wrap = el("label", label);
    const input = el("input");
    input.name = key;
    input.type = type;
    input.required = true;
    if (value) input.value = value;
    if (type === "file") input.accept = "image/png,image/jpeg";
    wrap.append(input);
    node.append(wrap);
  }
  const go = el("button", submit);
  node.append(go);
  node.onsubmit = async (event) => {
    event.preventDefault();
    go.disabled = true;
    try {
      await handler(Object.fromEntries(new FormData(node)));
    } catch (error) {
      message(error);
    } finally {
      go.disabled = false;
    }
  };
  return node;
}
async function refreshUser() {
  const res = await fetch("/api/profile");
  if (!res.ok && res.status !== 401) throw new Error("Profile unavailable.");
  profile = res.ok ? await res.json() : null;
  document.querySelector("#admin-link").hidden = !profile?.admin;
}
async function showProfile() {
  await refreshUser();
  if (profile) {
    body.append(
      el("p", profile.email),
      form(
        "Profile",
        [["name", "Display name", "text", profile.name]],
        "Save",
        async (values) => {
          await api("/profile", "PATCH", values);
          await openPanel("account");
        },
      ),
    );
    body.append(
      form(
        "Profile image",
        [["image", "PNG or JPEG (up to 320 KB)", "file"]],
        "Upload",
        async ({ image }) => {
          if (image.size > 320000)
            throw new Error("Choose an image under 320 KB.");
          const bytes = new Uint8Array(await image.arrayBuffer());
          const encoded = btoa(
            Array.from(bytes, (byte) => String.fromCharCode(byte)).join(""),
          );
          await api("/profile/avatar", "PUT", { image: encoded });
          await openPanel("account");
        },
      ),
    );
    const imgResponse = await fetch("/api/profile/avatar");
    if (imgResponse.ok) {
      const img = el("img");
      img.src = "/api/profile/avatar";
      img.alt = "Your profile image";
      img.width = 80;
      body.append(img);
    }
    body.append(
      button("Sign out", async () => {
        await api("/logout", "POST");
        checkoutKey = null;
        await openPanel("account");
      }),
    );
    return;
  }
  const email = ["email", "Email", "email"],
    pass = ["password", "Password (12–128 characters)", "password"];
  const recovery = (result) => {
    body.replaceChildren(
      el("h3", "Save your recovery code"),
      el("p", "Store this code privately. It is shown once."),
      el("code", result.recovery_code),
      button("Return to sign in", () => openPanel("account")),
    );
  };
  body.append(
    form("Sign in", [email, pass], "Sign in", async (values) => {
      await api("/login", "POST", values);
      await openPanel("account");
    }),
    form(
      "Create an account",
      [["name", "Display name", "text"], email, pass],
      "Register",
      async (values) => recovery(await api("/register", "POST", values)),
    ),
    form(
      "Recover your account",
      [
        email,
        ["recovery_code", "Saved recovery code", "password"],
        ["new_password", "New password", "password"],
      ],
      "Reset password",
      async (values) => recovery(await api("/recovery", "POST", values)),
    ),
  );
}
async function showCart() {
  const cart = await api("/cart");
  if (!cart.items.length) {
    body.append(el("p", "Your cart is empty."));
    return;
  }
  for (const item of cart.items) {
    const row = el("div");
    row.className = "row";
    const qty = el("input");
    qty.type = "number";
    qty.min = 0;
    qty.max = 99;
    qty.value = item.quantity;
    qty.setAttribute("aria-label", "Quantity of " + item.name);
    row.append(
      el("strong", item.name),
      el("span", money(item.cents)),
      qty,
      button("Update", async () => {
        await api("/cart/" + item.id, "PUT", { quantity: Number(qty.value) });
        checkoutKey = null;
        await openPanel("cart");
      }),
    );
    body.append(row);
  }
  body.append(
    el("p", "Total " + money(cart.total)),
    button("Place order", async () => {
      checkoutKey ||= crypto.randomUUID();
      await api("/orders", "POST", { request_key: checkoutKey });
      checkoutKey = null;
      await openPanel("orders");
    }),
  );
}
async function showOrders() {
  const orders = await api("/orders");
  if (!orders.length) body.append(el("p", "No orders yet."));
  for (const order of orders) {
    body.append(
      button("Receipt #" + order.id + " · " + money(order.total), async () => {
        const receipt = await api("/orders/" + order.id);
        body.replaceChildren(
          el("h3", "Receipt #" + receipt.id),
          el("p", new Date(receipt.placed_at).toLocaleString()),
        );
        for (const line of receipt.items)
          body.append(
            el(
              "p",
              line.name +
                " × " +
                line.quantity +
                " · " +
                money(line.quantity * line.cents),
            ),
          );
        body.append(
          el("strong", "Total " + money(receipt.total)),
          button("All orders", () => openPanel("orders")),
        );
      }),
    );
  }
}
async function showAdmin() {
  const result = await api("/admin");
  body.append(
    el(
      "p",
      result.stats.accounts +
        " accounts · " +
        result.stats.orders +
        " orders · " +
        money(result.stats.revenue_cents) +
        " revenue",
    ),
  );
  for (const u of result.users) {
    const row = el("div");
    row.className = "row";
    row.append(el("span", u.name + " · " + u.email));
    if (!u.admin)
      row.append(
        button(u.active ? "Disable" : "Enable", async () => {
          await api("/admin/users/" + u.id, "PATCH", { active: !u.active });
          await openPanel("admin");
        }),
      );
    body.append(row);
  }
}
async function showTraining() {
  for (const item of await api("/training")) {
    const section = el("details");
    section.append(
      el("summary", item.title + " · " + item.id),
      el("p", item.kind.replaceAll("_", " ") + " · " + item.mode),
      el("code", item.endpoint),
      el("p", item.review_prompt),
      el("p", item.remediation),
      el("p", item.validation),
    );
    if (item.kind === "live_specimen") {
      const link = el("a", "Open specimen");
      link.href = item.endpoint.split(" ")[1];
      section.append(link);
    }
    body.append(section);
  }
}
async function openPanel(name) {
  body.replaceChildren();
  document.querySelector("#panel-title").textContent = name;
  notice.textContent = "";
  if (!panel.open) panel.showModal();
  await {
    account: showProfile,
    cart: showCart,
    orders: showOrders,
    admin: showAdmin,
    training: showTraining,
  }[name]();
}
for (const nav of document.querySelectorAll("[data-panel]"))
  nav.onclick = () => openPanel(nav.dataset.panel).catch(message);
for (const add of document.querySelectorAll("[data-add]"))
  add.onclick = async () => {
    add.disabled = true;
    try {
      if (!profile) {
        await openPanel("account");
        return;
      }
      const cart = await api("/cart"),
        id = Number(add.dataset.add);
      const item = cart.items.find((i) => i.id === id);
      await api("/cart/" + id, "PUT", { quantity: (item?.quantity || 0) + 1 });
      checkoutKey = null;
      notice.textContent = "Added to your cart.";
    } catch (error) {
      message(error);
    } finally {
      add.disabled = false;
    }
  };
document.querySelector("#close").onclick = () => panel.close();
refreshUser().catch(message);
