def build_whatsapp_acknowledgement(
    customer_name: str
) -> str:

    name = " ".join(

        customer_name.split()

    )

    greeting = (

        f"Hello {name},"

        if name

        else "Hello,"

    )

    lines = [

        greeting,

        "",

        "Thank you for submitting your enquiry "

        "to Ivory Construction.",

        "",

        "Your requirement has been received. "

        "You can review your enquiry and available "

        "updates in your Hollovest customer workspace.",

        "",

        "If you would like assistance, please let "

        "our team know.",

        "",

        "To stop receiving WhatsApp follow-ups, "

        "reply STOP or update your communication preferences.",

        "",

        "Regards,",

        "Ivory Construction"

    ]

    return "\n".join(lines)

def build_simulated_message(
    customer_name: str
) -> str:

    return (

        "SIMULATION ONLY — NOT SENT TO WHATSAPP\n\n"

        + build_whatsapp_acknowledgement(

            customer_name

        )

    )