"""Service-specific questions; do not assume availability, costs or scope."""
QUESTIONS = {
    'construction': ('What type of building, number of floors and construction scope are required?', 'Is the land ready, and are drawings or approvals available?'),
    'interiors': ('Which rooms need interior work, and what style or material preferences do you have?', 'Is the property occupied or ready for installation?'),
    'renovation': ('Which areas need renovation and what is their current condition?', 'Will the property remain occupied during the work?'),
    'architecture': ('Do you need concept drawings, approval drawings or detailed architectural plans?', 'What are the site constraints and intended building use?'),
    'consultation': ('What decision or issue would you like our specialist to help with?',),
    'real_estate': ('Are there any non-negotiable amenities or property preferences?',),
}

def service_questions(service):
    return list(QUESTIONS.get(service, ()))
