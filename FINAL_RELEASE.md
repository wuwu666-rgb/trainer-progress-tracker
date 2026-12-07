# Final Release

## Resume a workout from the client home page

Clients can select **Continue workout** under **In progress** on their home page to reopen a saved workout at the first unfinished set. Previously entered results stay in the draft. Completing the workout removes its resume button from **Home**.

### Manual acceptance test

Use the [local demo accounts](README.md#local-demo-accounts). If the accounts are not linked yet, follow the invitation steps in [Try the trainer-to-client flow](README.md#try-the-trainer-to-client-flow).

| Step | Action | Expected result |
| --- | --- | --- |
| 1 | As the trainer, open **Clients**, select **Plan workout** for the linked client, and choose **Start from scratch**. Name the plan `Leg Day`, add `Squat` with **3 sets × 8 reps**, and assign it. | The plan detail page shows the client’s name and the three-set squat target. |
| 2 | Sign in as the client. From **Home**, open **Leg Day** and select **Start workout**. | The recording page opens at **Set 1 of 3**. |
| 3 | Enter **8** reps for set 1 and **7** for set 2. Leave the weights and set 3 blank. Select **Save draft**. | The page displays **Draft saved**. |
| 4 | Return to **Home**. Under **In progress**, select **Continue workout** beside **Leg Day**. | One click opens **Squat · Set 3 of 3**, with the reps field empty. |
| 5 | Select **Review all sets**. | Sets 1 and 2 still show **8** and **7** reps respectively. Set 3 is blank. |
| 6 | Enter **6** reps for set 3, select **Save workout**, confirm, and return to **Home**. | The **Continue workout** button for **Leg Day** is gone. |

**Manual test result:** Passed in the local app. The client resumed at set 3, verified both saved results, and confirmed that the resume button disappeared after completion.

## View a client’s latest completed workout

The **Clients** page shows the date, workout name, and number of recorded sets for each client’s latest completed workout. Drafts are excluded. Clients without a completed workout show **No completed workouts yet**. Select **View history** to see the full record.

### Acceptance checks

| Action | Expected result |
| --- | --- |
| Complete the `Leg Day` workout from the previous walkthrough, then sign in as the trainer and open **Clients**. | The linked client’s card shows **Last completed workout**, the workout date, **Leg Day**, and **3 sets**. |
| Start another workout for the same client and save it as a draft. | The card still shows **Leg Day** as the latest completed workout. |
| Open **View history** on the client card. | The trainer can open the completed workout and inspect the recorded sets. |

The regression test covers completed sessions, newer drafts, legacy cardio records, empty histories, and visibility across trainer accounts.

## Verify an email address at registration

When a new trainer or client submits the registration form, OneTrainer uses Firebase Authentication to send a confirmation link to the submitted address. The app allows the first sign-in after Firebase confirms the email. See [email verification setup](README.md#email-verification-for-new-registrations) for the default project and configuration override.

### Manual acceptance test

| Step | Action | Expected result |
| --- | --- | --- |
| 1 | Register with an unused email address you can access, choose a role, and select **Create account**. | OneTrainer shows **Check your email**, and a confirmation email arrives. |
| 2 | Try to log in using the new email and password before opening the confirmation link. | OneTrainer blocks sign-in and asks you to confirm your email. |
| 3 | Open the confirmation email and click its link. | Firebase displays a confirmation that the email address has been verified. |
| 4 | Return to OneTrainer and log in using the same email and password. | OneTrainer opens the home page for the selected role. |

**Manual test result:** Passed with a real inbox. OneTrainer blocked sign-in before the confirmation link was opened and allowed sign-in afterward.
