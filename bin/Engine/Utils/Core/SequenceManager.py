import copy


class SequenceManager:
    def __init__(self, Steps=None):
        self.Original = copy.deepcopy(Steps or [])
        self.Steps = copy.deepcopy(Steps or [])
        self.Selected = set(range(len(self.Steps)))

    def Select(self, Index, Selected=True):
        if Index < 0 or Index >= len(self.Steps):
            raise IndexError("Step number is outside this sequence.")
        if Selected:
            self.Selected.add(Index)
        else:
            self.Selected.discard(Index)

    def SelectAll(self):
        self.Selected = set(range(len(self.Steps)))

    def SelectNone(self):
        self.Selected = set()

    def Toggle(self, Index):
        self.Select(Index, Index not in self.Selected)

    def Move(self, Index, Offset):
        NewIndex = Index + Offset
        if Index < 0 or Index >= len(self.Steps) or NewIndex < 0 or NewIndex >= len(self.Steps):
            raise IndexError("Step cannot be moved outside the sequence.")
        self.Steps[Index], self.Steps[NewIndex] = self.Steps[NewIndex], self.Steps[Index]
        NewSelected = set()
        for SelectedIndex in self.Selected:
            if SelectedIndex == Index:
                NewSelected.add(NewIndex)
            elif SelectedIndex == NewIndex:
                NewSelected.add(Index)
            else:
                NewSelected.add(SelectedIndex)
        self.Selected = NewSelected

    def Edit(self, Index, Values):
        if Index < 0 or Index >= len(self.Steps):
            raise IndexError("Step number is outside this sequence.")
        Step = dict(self.Steps[Index])
        Step.update(Values or {})
        self.Steps[Index] = Step

    def Delete(self, Index):
        if Index < 0 or Index >= len(self.Steps):
            raise IndexError("Step number is outside this sequence.")
        self.Steps.pop(Index)
        self.Selected = {
            SelectedIndex - 1 if SelectedIndex > Index else SelectedIndex
            for SelectedIndex in self.Selected
            if SelectedIndex != Index
        }

    def Clear(self):
        self.Steps = []
        self.Selected = set()

    def Reset(self):
        self.Steps = copy.deepcopy(self.Original)
        self.Selected = set(range(len(self.Steps)))

    def GetSelectedSteps(self):
        return [Step for Index, Step in enumerate(self.Steps) if Index in self.Selected]

    def HasChanges(self):
        return self.Steps != self.Original
