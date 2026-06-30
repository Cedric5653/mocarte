from celery import shared_task


@shared_task
def process_document(document_id):
    """Numérise un document (Sprint 4).

    Étapes à implémenter :
      1) charger le DocumentReference et son fichier ;
      2) OCR du fichier (Tesseract via pytesseract, ou EasyOCR) -> texte ;
      3) extraction structurée (date, médicament, diagnostic) ;
      4) enregistrer extracted_text et laisser status=PENDING (validation par le soignant).
    """
    from patients.models import DocumentReference

    try:
        document = DocumentReference.objects.get(pk=document_id)
    except DocumentReference.DoesNotExist:
        return

    # TODO: implémenter l'OCR réel.
    # import pytesseract
    # from PIL import Image
    # document.extracted_text = pytesseract.image_to_string(Image.open(document.file.path), lang="fra")
    if not document.extracted_text:
        document.extracted_text = "[OCR à implémenter — Sprint 4]"
    document.source = "OCR"
    document.save(update_fields=["extracted_text", "source"])
