# snippet: run the real list walk and show its trace.
InitializeMsg
$w=Main
if($request.tab -eq 'friends'){
 $list=FullList $w @('친구','Friends') 'ContactList'
 $walk=CollectMainList $w $list @('ContactFriendDelegate','ContactMeDelegate') 100000 ([int]$request.budget)
}else{
 $list=FullList $w @('채팅','Chats') 'ChatRoomList'
 $walk=CollectMainList $w $list @('ChatRoomItemDelegate') 100000 ([int]$request.budget)
}
$tr=@($walk.trace)
@{entries=@($walk.entries).Count;complete=$walk.complete;gaps=$walk.gaps;pages=$walk.pages;ms=$walk.elapsed_ms;head=@($tr | Select-Object -First 8);tail=@($tr | Select-Object -Last 5)}
