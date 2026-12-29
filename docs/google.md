# Gmail and Calendar through Google

About ten minutes, once. Google asks each person to make a "client" for JARVIS in their own Google account. Nothing here costs money. The names of Google's buttons can change a little.

JARVIS can read your mail, write drafts and read, add and change appointments. It has no way to send or delete: you press Send in Gmail yourself.

## 1. Make a project

1. Open <https://console.cloud.google.com/> and sign in with the Google account whose mail JARVIS should read.
2. Click the project name at the top, then **New project**. Name it `JARVIS` and press **Create**. Make sure it is selected.

## 2. Switch on the four services

Open each link and press **Enable**:

- <https://console.cloud.google.com/apis/library/gmail.googleapis.com>
- <https://console.cloud.google.com/apis/library/gmailmcp.googleapis.com>
- <https://console.cloud.google.com/apis/library/calendar-json.googleapis.com>
- <https://console.cloud.google.com/apis/library/calendarmcp.googleapis.com>

## 3. Say who may use it (this avoids signing in every week)

Open <https://console.cloud.google.com/auth/overview> and press **Get started**. Give the app any name, such as `JARVIS`, and your address.

For **Audience**, choose what keeps you signed in:

- **Personal**, if Google offers it. Only your own account can use the client, and the sign-in does not run out after a week. Google does not let you change this later.
- **Internal**, if your account belongs to a company that offers it.
- Otherwise **External**. A new External app is in "Testing", where Google ends the sign-in **every 7 days**. After the next step, open **Audience** and press **Publish app**. Google may then warn that the app is not verified; it is your own app, so choose **Advanced** and continue. If you stay in Testing instead, add your address under **Test users**.

Under **Data Access**, press **Add or remove scopes**, paste these lines, then **Update** and **Save**:

```
https://www.googleapis.com/auth/gmail.readonly
https://www.googleapis.com/auth/gmail.compose
https://www.googleapis.com/auth/calendar.calendarlist.readonly
https://www.googleapis.com/auth/calendar.events.freebusy
https://www.googleapis.com/auth/calendar.events.readonly
https://www.googleapis.com/auth/calendar.events
```

## 4. Make the client

1. Open **Clients** and press **Create client**.
2. For the application type choose **Desktop app**.
3. Tick **Use this client for an AI-powered agent**, if it is shown. Without it Google answers "invalid token".
4. Press **Create** and copy the **Client ID** and the **Client secret**. Google shows the secret only now.

## 5. Connect in JARVIS

Open **Settings → Plugins → Apps**, then **Gmail (Google's connection)**. Paste both values and press **Sign in**. Your browser opens; allow everything it asks for. Then do the same for **Google Calendar (Google's connection)**: the two fields are already filled in.

The values are stored encrypted on this computer, where the other sign-ins are.

## If something goes wrong

| What you see | What to do |
|---|---|
| "Google no longer lets JARVIS in" | Press **Connect again** on the card. If it happens every week, the app is still in "Testing": see step 3. |
| "invalid token" | The box from step 4 is not ticked. Make a new client. |
| Access blocked by your company | Your administrator has to allow it. |

To take the access away, press **Remove** in JARVIS, or remove the app at <https://myaccount.google.com/connections>.

The Gmail and Calendar plugins that JARVIS had before work as before. You do not need them for this.
