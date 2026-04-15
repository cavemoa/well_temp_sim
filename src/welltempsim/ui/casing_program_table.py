from __future__ import annotations

from dataclasses import dataclass, replace

from PySide6.QtCore import QAbstractTableModel, QModelIndex, Qt
from PySide6.QtWidgets import QComboBox, QDoubleSpinBox, QStyledItemDelegate

from welltempsim.domain import GeometryCatalog


@dataclass(frozen=True)
class CasingProgramRow:
    name: str
    role: str
    casing_name: str
    shoe_depth_m: float
    cement_top_m: float
    fill_above_cement: str = "water"
    top_depth_m: float = 0.0


class CasingProgramTableModel(QAbstractTableModel):
    COLUMN_STRING = 0
    COLUMN_CASING = 1
    COLUMN_HOLE = 2
    COLUMN_SHOE = 3
    COLUMN_CEMENT_TOP = 4
    COLUMN_FILL = 5

    HEADERS = (
        "String",
        "Casing",
        "Hole (in)",
        "Shoe (m TVD)",
        "Cement top (m TVD)",
        "Annulus fill above cement",
    )
    FILL_OPTIONS = ("water", "cement")
    FILL_LABELS = {"water": "Water", "cement": "Cement"}

    def __init__(self, geometry_catalog: GeometryCatalog, rows: list[CasingProgramRow]):
        super().__init__()
        self.geometry_catalog = geometry_catalog
        self._rows = list(rows)

    def rowCount(self, parent=QModelIndex()):
        if parent.isValid():
            return 0
        return len(self._rows)

    def columnCount(self, parent=QModelIndex()):
        if parent.isValid():
            return 0
        return len(self.HEADERS)

    def headerData(self, section, orientation, role=Qt.DisplayRole):
        if role != Qt.DisplayRole:
            return None
        if orientation == Qt.Horizontal and 0 <= section < len(self.HEADERS):
            return self.HEADERS[section]
        return super().headerData(section, orientation, role)

    def flags(self, index):
        if not index.isValid():
            return Qt.ItemIsEnabled
        base_flags = Qt.ItemIsEnabled | Qt.ItemIsSelectable
        if index.column() in (
            self.COLUMN_CASING,
            self.COLUMN_SHOE,
            self.COLUMN_CEMENT_TOP,
            self.COLUMN_FILL,
        ):
            base_flags |= Qt.ItemIsEditable
        return base_flags

    def data(self, index, role=Qt.DisplayRole):
        if not index.isValid():
            return None

        row = self._rows[index.row()]
        tubular = self.geometry_catalog.casing_by_name(row.casing_name)
        column = index.column()

        if role == Qt.DisplayRole:
            if column == self.COLUMN_STRING:
                return row.name
            if column == self.COLUMN_CASING:
                return row.casing_name
            if column == self.COLUMN_HOLE:
                return f"{tubular.hole_diameter_in:.2f}"
            if column == self.COLUMN_SHOE:
                return f"{row.shoe_depth_m:.0f}"
            if column == self.COLUMN_CEMENT_TOP:
                return f"{row.cement_top_m:.0f}"
            if column == self.COLUMN_FILL:
                return self.FILL_LABELS.get(row.fill_above_cement, row.fill_above_cement.title())
        if role == Qt.EditRole:
            if column == self.COLUMN_CASING:
                return row.casing_name
            if column == self.COLUMN_SHOE:
                return row.shoe_depth_m
            if column == self.COLUMN_CEMENT_TOP:
                return row.cement_top_m
            if column == self.COLUMN_FILL:
                return row.fill_above_cement
        if role == Qt.TextAlignmentRole:
            if column in (self.COLUMN_HOLE, self.COLUMN_SHOE, self.COLUMN_CEMENT_TOP):
                return int(Qt.AlignRight | Qt.AlignVCenter)
            return int(Qt.AlignLeft | Qt.AlignVCenter)
        if role == Qt.ToolTipRole and column == self.COLUMN_FILL:
            return "Below the cement top, the external annulus is always treated as cement."
        return None

    def setData(self, index, value, role=Qt.EditRole):
        if role != Qt.EditRole or not index.isValid():
            return False

        row = self._rows[index.row()]
        updated_row = row
        column = index.column()

        try:
            if column == self.COLUMN_CASING:
                casing_name = str(value)
                self.geometry_catalog.casing_by_name(casing_name)
                updated_row = replace(row, casing_name=casing_name)
            elif column == self.COLUMN_SHOE:
                updated_row = replace(row, shoe_depth_m=max(0.0, float(value)))
            elif column == self.COLUMN_CEMENT_TOP:
                updated_row = replace(row, cement_top_m=max(0.0, float(value)))
            elif column == self.COLUMN_FILL:
                fill_value = str(value).strip().lower()
                if fill_value not in self.FILL_OPTIONS:
                    return False
                updated_row = replace(
                    row,
                    fill_above_cement=fill_value,
                    cement_top_m=row.top_depth_m if fill_value == "cement" else row.cement_top_m,
                )
            else:
                return False
        except (TypeError, ValueError):
            return False

        if updated_row == row:
            return False

        self._rows[index.row()] = updated_row
        left = self.index(index.row(), 0)
        right = self.index(index.row(), self.columnCount() - 1)
        self.dataChanged.emit(left, right, [Qt.DisplayRole, Qt.EditRole])
        return True

    def rows(self) -> list[CasingProgramRow]:
        return list(self._rows)

    def production_row_index(self) -> int:
        for index, row in enumerate(self._rows):
            if row.role == "production":
                return index
        return len(self._rows) - 1

    def production_row(self) -> CasingProgramRow:
        return self._rows[self.production_row_index()]

    def set_production_depths(self, shoe_depth_m: float, cement_top_m: float) -> None:
        row_index = self.production_row_index()
        row = self._rows[row_index]
        updated_row = replace(
            row,
            shoe_depth_m=max(0.0, float(shoe_depth_m)),
            cement_top_m=max(0.0, float(cement_top_m)),
        )
        if updated_row == row:
            return
        self._rows[row_index] = updated_row
        left = self.index(row_index, 0)
        right = self.index(row_index, self.columnCount() - 1)
        self.dataChanged.emit(left, right, [Qt.DisplayRole, Qt.EditRole])


class ComboOptionsDelegate(QStyledItemDelegate):
    def __init__(self, options: list[tuple[str, str]], parent=None):
        super().__init__(parent)
        self.options = list(options)

    def createEditor(self, parent, option, index):
        editor = QComboBox(parent)
        for label, value in self.options:
            editor.addItem(label, value)
        return editor

    def setEditorData(self, editor, index):
        value = index.model().data(index, Qt.EditRole)
        combo_index = editor.findData(value)
        if combo_index >= 0:
            editor.setCurrentIndex(combo_index)

    def setModelData(self, editor, model, index):
        model.setData(index, editor.currentData(), Qt.EditRole)

    def updateEditorGeometry(self, editor, option, index):
        editor.setGeometry(option.rect)


class DepthSpinDelegate(QStyledItemDelegate):
    def createEditor(self, parent, option, index):
        editor = QDoubleSpinBox(parent)
        editor.setRange(0.0, 12000.0)
        editor.setDecimals(0)
        editor.setSingleStep(50.0)
        return editor

    def setEditorData(self, editor, index):
        value = index.model().data(index, Qt.EditRole)
        editor.setValue(float(value))

    def setModelData(self, editor, model, index):
        model.setData(index, editor.value(), Qt.EditRole)

    def updateEditorGeometry(self, editor, option, index):
        editor.setGeometry(option.rect)
