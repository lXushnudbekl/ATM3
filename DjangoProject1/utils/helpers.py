PAGINATION_AMOUNT_TRANSFER_HISTORY = 6

def pagination_counter(self):
    page_number = self.request.GET.get("page", 1)
    start_count = (int(page_number) - 1) * self.paginate_by
    return start_count
