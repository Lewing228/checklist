from openpyxl.styles import Side, Font, Border
from openpyxl.utils import get_column_letter


def set_cell_size_according_to_content(sheet):
    for col_num, column in enumerate(sheet.columns, 1):
        max_length = 0
        column = [cell for cell in column]
        for cell in column:
            try:
                if len(str(cell.value)) > max_length:
                    max_length = len(cell.value)
            except:
                pass
        adjusted_width = (max_length + 8)
        # Increase the width for the first column
        if col_num == 1:
            adjusted_width = 10  # Add 5 to the width for the first column
        sheet.column_dimensions[get_column_letter(column[0].column)].width = adjusted_width


def set_borders(cell, max_row, max_col):
    thin_border = Border(left=Side(style='thin'), right=Side(style='thin'), top=Side(style='thin'),
                         bottom=Side(style='thin'))

    # Check if the cell is on the edge of the range and apply thick border
    if cell.row == 1:
        thin_border.top = Side(style='thin')
    if cell.row == max_row:
        thin_border.bottom = Side(style='thin')
    if cell.column == 1:
        thin_border.left = Side(style='thin')
    if cell.column == max_col:
        thin_border.right = Side(style='thin')

    cell.border = thin_border
    cell.font = Font(name='Times New Roman', size=14)
