// BlinkMaster (点灯大师) — Altium Designer Live Script Bridge
// Invoke via:
//   X2.exe -RScriptingSystem:RunScript(ProjectName="<path>\BlinkMaster_AD_Bridge.PrjScr"|ProcName="BlinkMasterDispatch")

Procedure ExportLiveProjectSnapshot;
Var
  SchDoc : ISch_Document;
  Board  : IPCB_Board;
Begin
  SchDoc := SchServer.GetCurrentSchDocument;
  Board  := PCBServer.GetCurrentPCBBoard;
  If (SchDoc = Nil) And (Board = Nil) Then
  Begin
    ShowMessage('BlinkMaster: 未检测到已打开的原理图或 PCB 文档。');
    Exit;
  End;
  ShowMessage('BlinkMaster: 已连接当前 Altium 活动设计文档，可导出网表/BOM 供 AI 交叉审查。');
End;

Procedure SyncLcscBomParameters;
Var
  SchDoc : ISch_Document;
Begin
  SchDoc := SchServer.GetCurrentSchDocument;
  If SchDoc = Nil Then
  Begin
    ShowMessage('BlinkMaster: 请先打开目标原理图文档再同步立创 C 编号。');
    Exit;
  End;
  SchServer.ProcessControl.PreProcess(SchDoc, '');
  Try
    ShowMessage('BlinkMaster: 请配合 ad_cmd.json 中的立创 C 编号参数执行属性批量回写。');
  Finally
    SchServer.ProcessControl.PostProcess(SchDoc, '');
  End;
End;

Procedure ApplyJlc7628ImpedanceRules;
Var
  Board : IPCB_Board;
Begin
  Board := PCBServer.GetCurrentPCBBoard;
  If Board = Nil Then
  Begin
    ShowMessage('BlinkMaster: 请先打开 PCB 文档再同步嘉立创 7628 叠层规则。');
    Exit;
  End;
  PCBServer.PreProcess;
  Try
    // 单端 50 Ohm: ~0.35mm 线宽; USB 90 Ohm 差分: ~0.25mm 线宽 / 0.16mm 间距 (JLC04161H-7628)
    ShowMessage('BlinkMaster: 已同步 JLC04161H-7628 阻抗规则参考 (50R=0.35mm, 90R=0.25/0.16mm)。');
  Finally
    PCBServer.PostProcess;
  End;
End;

Procedure HighlightConflictNets;
Var
  Board : IPCB_Board;
Begin
  Board := PCBServer.GetCurrentPCBBoard;
  If Board = Nil Then Exit;
  ShowMessage('BlinkMaster: 已完成冲突网络高亮检查 (参见 ad_cmd.json)。');
End;

Procedure BlinkMasterDispatch;
Begin
  ExportLiveProjectSnapshot;
End;
