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
