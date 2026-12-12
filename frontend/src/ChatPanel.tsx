import { useState, useEffect, type ChangeEvent, type FormEvent } from "react";
import { getApiUrl } from "./config";

type ChatMessage = {type: string, content: string, channel: string}
type Choice = {value: string, label: string}
type Pending = {question: string, channel: string, choices: Choice[] | null, error: string | null}
type ChatResponse = {thread_id: string, messages: ChatMessage[], pending: Pending | null, complete: boolean}

type ChatPanelProps = {
    onReturnFinalized: () => void
    onBackendError: () => void
}

function errorMessage(status: number){
    if (status === 404 || status === 409) return "This conversation is no longer available. Refresh the page to start a new one."
    if (status === 422) return "Please type an answer of up to 2000 characters."
    return "Something went wrong. Please try again."
}

export function ChatPanel({onReturnFinalized, onBackendError} : ChatPanelProps){
    const [threadID, setThreadID] = useState <string | null>(null)
    const [messages, setMessages] = useState <ChatMessage[]>([])
    const [pending, setPending] = useState <Pending | null>(null)
    const [inputValue, setInputValue] = useState <string>('')
    const [isComplete, setIsComplete] = useState <boolean>(false)
    const [isSending, setIsSending] = useState <boolean>(false)
    const [errorText, setErrorText] = useState <string | null>(null)

    // Every response has the same shape: the visible messages, the question the graph waits on (if any), and whether the run is over.
    function applyResponse(data : ChatResponse){
        setThreadID(data.thread_id)
        setMessages(data.messages)
        setPending(data.pending)
        if (data.complete){
            setIsComplete(true)
            onReturnFinalized()
        }
    }

    useEffect(() => {
        async function startConversation(){
            try {
                const base_url = await getApiUrl()
                const response = await fetch(`${base_url}/returns/start`, {method:'post'})
                if (!response.ok) {
                    throw new Error(`Error: ${response.status}`)
                }
                applyResponse(await response.json())
            }
            catch (error) {
                console.error(error)
                onBackendError()
            }
        }

        startConversation()
        }, []
    )

    // The pending question is shown as the last message, in the chat of the channel it belongs to.
    const shown = pending ? [...messages, {type: "ai", content: pending.question, channel: pending.channel}] : messages
    const manager_channel_messages = shown.filter(message => message.channel === "manager")
    const customer_channel_messages = shown.filter(message => message.channel === "customer")

    function handleInputChange(e : ChangeEvent <HTMLInputElement>){
        setInputValue(e.target.value)
    }

    async function sendAnswer(answer : string){
        if (!threadID || isSending || !answer.trim()) return
        setIsSending(true)
        setErrorText(null)
        try {
            const base_url = await getApiUrl()
            const body = {"thread_id": threadID, "customer_answer": answer}
            const response = await fetch(`${base_url}/returns/resume`, {
                method: "post",
                headers: {"Content-Type": "application/json"},
                body: JSON.stringify(body)
            })

            if (!response.ok) {
                setErrorText(errorMessage(response.status))
                return
            }

            applyResponse(await response.json())
            setInputValue('')
        }
        catch (error) {
            console.error(error)
            setErrorText("Could not reach the server. Please try again.")
        }
        finally {
            setIsSending(false)
        }
    }

    function handleFormSubmit(e : FormEvent <HTMLFormElement>){
        e.preventDefault()
        sendAnswer(inputValue)
    }


    // An error shows under the chat whose control was used.
    const errorLine = errorText && <p className="text-red-600 py-2">{errorText}</p>

    return (

        <div className="max-w-3/5 mx-auto">
            <div className="py-4" aria-label="Manager chat" role="region">
                <h2 className="text-xl py-2">Manager Chat</h2>
                <ul className="flex flex-col gap-2 px-4 py-4 h-50 overflow-y-auto bg-slate-800">
                    {manager_channel_messages.map((message, index) =>
                        <li className={
                            `rounded-xl p-1 max-w-4/6 whitespace-pre-line ${message.type == 'ai' ?
                                'self-start bg-orange-400' :
                                ' self-end bg-green-400'}
                            `} key={index}>{message.content}</li>
                    )}
                </ul>
                {pending?.channel === "manager" && pending.choices && (
                    <div className="flex justify-end gap-2 px-2 py-4 bg-slate-800">
                        {pending.choices.map(choice =>
                            <button key={choice.value} disabled={isSending} onClick={() => sendAnswer(choice.value)} className="bg-white px-1 rounded-lg hover:bg-blue-400 disabled:opacity-50">{choice.label}</button>
                        )}
                    </div>
                )}
                {pending?.channel === "manager" && errorLine}
            </div>

            <div className="py-4" aria-label="Customer chat" role="region">
                <h2 className="text-xl py-2">Customer Chat</h2>
                <ul className="flex flex-col gap-2 px-4 py-4 h-70 overflow-y-auto bg-slate-800">
                    {customer_channel_messages.map((message, index) =>
                        <li className={
                            `rounded-xl p-1 max-w-4/6 ${message.type == 'ai' ?
                                'self-start bg-orange-400' :
                                'self-end bg-blue-400'}
                            `} key={index}>{message.content}</li>
                    )}
                </ul>
                {pending?.channel === "customer" && (
                    <div className="flex justify-end px-2 py-4 bg-slate-800">
                        <form className="flex gap-2" onSubmit={handleFormSubmit}>
                            <input className="bg-white" onChange={handleInputChange} value={inputValue} disabled={isSending} type="text" />
                            <button disabled={isSending} className="bg-white px-1 rounded-lg hover:bg-blue-400 disabled:opacity-50">Submit</button>
                        </form>
                    </div>
                )}
                {pending?.channel === "manager" && <p className="text-slate-500 py-2">Waiting for the manager's decision.</p>}
                {pending?.channel !== "manager" && errorLine}
            </div>

            {isComplete && <p className="text-emerald-600 text-xl py-6">Thank you for using this demo!</p>}
        </div>

    )
}
